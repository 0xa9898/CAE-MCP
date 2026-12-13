# IronPython 2.7 in Mechanical 2023 R1. Input is data, never Python source.
import json, traceback, os, math

def save_json(name, data):
    with open(os.path.join(folder, name), "w") as stream:
        stream.write(json.dumps(data, ensure_ascii=True))

def progress(message):
    with open(os.path.join(folder, "progress.txt"), "a") as stream:
        stream.write(message + "\n")

def catalog(bodies):
    items = []
    for index, body in enumerate(bodies):
        geo = body.GetGeoBody()
        if str(geo.BodyType) != "GeoBodySolid":
            raise ValueError("Only solid bodies are supported")
        item = dict(body=index+1, name=body.Name, material=body.Material,
                    volumeMm3=geo.Volume, boundsMm=list(geo.GetBoundingBox()), faces=[], edges=[])
        for face in geo.Faces:
            item["faces"].append(dict(id=face.Id, centerMm=list(face.Centroid),
                type=str(face.SurfaceType).replace("GeoSurface","").lower(),
                areaMm2=face.Area, boundsMm=list(face.GetBoundingBox())))
        for edge in geo.Edges:
            item["edges"].append(dict(id=edge.Id, centerMm=list(edge.Centroid),
                type=str(edge.CurveType), lengthMm=edge.Length, boundsMm=list(edge.GetBoundingBox())))
        items.append(item)
    if not items:
        raise ValueError("STEP contains no solid bodies")
    return items

def select(scope, label):
    by = scope["by"]
    kind = "edges" if by == "edges" else "faces"
    entities = [e for b in inventory for e in b[kind]]
    if by == "side":
        side = scope["side"]
        axis = "XYZ".index(side[0])
        lowest = side.endswith("min")
        pos = axis if lowest else axis + 3
        value = (min if lowest else max)(b["boundsMm"][pos] for b in inventory)
        ids = [e["id"] for e in entities if e["type"] == "plane" and
               all(abs(e["boundsMm"][i]-value) < 1e-5 for i in [axis,axis+3])]
    elif by == "center":
        ids = [e["id"] for e in entities if scope["surface"] in ("any",e["type"]) and
               sum((x-y)**2 for x,y in zip(e["centerMm"],scope["centerMm"])) <= scope["toleranceMm"]**2]
    else:
        ids = scope["ids"]
        if len(set(ids)) != len(ids) or not set(ids).issubset(set(e["id"] for e in entities)):
            raise ValueError("Invalid or duplicate " + kind + " in " + label)
    if not ids or (by in ("side","center") and len(ids) != 1):
        raise ValueError("Expected one unambiguous match for " + label + ", got " + str(ids) + ". See geometry.json")
    info = ExtAPI.SelectionManager.CreateSelectionInfo(SelectionTypeEnum.GeometryEntities)
    info.Ids = ids
    selections[label] = ids
    return info

def bonded_contacts(model, pairs):
    if len(inventory) == 1:
        if pairs:
            raise ValueError("Contacts require multiple solids")
        return
    if not pairs:
        raise ValueError("Multiple bodies require explicit bonded contacts. See geometry.json")
    connections = model.Connections
    for auto in list(connections.GetChildren(DataModelObjectCategory.ContactRegion, True)):
        auto.Delete()
    owner = dict((f["id"],b["body"]) for b in inventory for f in b["faces"])
    links = []
    for i,pair in enumerate(pairs):
        contact = connections.AddContactRegion()
        name = "Bonded " + str(i+1)
        contact.Name = name
        contact.ContactType = ContactType.Bonded
        contact.SourceLocation = select(pair["source"], name+" source")
        contact.TargetLocation = select(pair["target"], name+" target")
        ends = [set(owner[x] for x in selections[name+" "+k]) for k in ("source","target")]
        if any(len(s)!=1 for s in ends) or ends[0]==ends[1]:
            raise ValueError("Bonded pairs must join two distinct bodies")
        links.append(ends[0]|ends[1])
    reached = set([1])
    for i in range(len(inventory)):
        for link in links:
            if reached & link:
                reached.update(link)
    if len(reached) != len(inventory):
        raise ValueError("Bonded contact graph is disconnected")

def quantity(value, unit):
    return Quantity(str(value) + " [" + unit + "]")

def configure(a, setup):
    kind = setup["type"]
    sol = a.Solution
    plots = []
    if kind in ("static","modal"):
        fixed = a.AddFixedSupport()
        fixed.Location = select(setup["fixed"], "Fixed")
        fixed.Name = "MCP Fixed"
    if kind == "static":
        for i,load in enumerate(setup["loads"]):
            remote = load.get("remote")
            force = a.AddRemoteForce() if remote else a.AddForce()
            name = "Force " + str(i+1)
            force.Location = select(load["scope"], name)
            if set(selections[name]) & set(selections["Fixed"]):
                raise ValueError("Load and support overlap")
            force.Name = name
            force.DefineBy = LoadDefineBy.Components
            for axis,value in zip("XYZ",load["forceN"]):
                getattr(force,axis+"Component").Output.SetDiscreteValue(0,quantity(value,"N"))
            if remote:
                force.Behavior = LoadBehavior.Deformable
                for axis,value in zip("XYZ",remote["pointMm"]):
                    setattr(force,axis+"Coordinate",quantity(value,"mm"))
                force.PinballRegion = quantity(remote["radiusMm"],"mm")
        reaction = sol.AddForceReaction()
        reaction.BoundaryConditionSelection = fixed
        plots = [("deformation",sol.AddTotalDeformation()),("stress",sol.AddEquivalentStress())]
        return plots,reaction
    if kind == "modal":
        a.AnalysisSettings.MaximumModesToFind = setup["modes"]
        for i in range(min(3,setup["modes"])):
            mode = sol.AddTotalDeformation()
            mode.Mode = i+1
            plots.append(("mode"+str(i+1),mode))
    if kind == "thermal":
        used = set()
        for i,bc in enumerate(setup["temperatures"]):
            temp = a.AddTemperature()
            key = "Temperature " + str(i+1)
            temp.Location = select(bc["scope"],key)
            if used.intersection(selections[key]):
                raise ValueError("Temperature boundaries overlap")
            used.update(selections[key])
            temp.Magnitude.Output.SetDiscreteValue(0,quantity(bc["celsius"],"C"))
        plots = [("temperature",sol.AddTemperature()),("flux",sol.AddTotalHeatFlux())]
    return plots,None

def extract(a, kind, plots, reaction):
    if str(a.Solution.Status) != "Done":
        raise ValueError("Solution status: "+str(a.Solution.Status)+". See solve.out")
    if kind == "static":
        return dict(displacementMm=plots[0][1].Maximum.Value, stressMPa=plots[1][1].Maximum.Value,
                    reactionN=[getattr(reaction,k+"Axis").Value for k in "XYZ"])
    if kind == "modal":
        data = a.GetResultsData()
        try:
            return dict(frequenciesHz=list(data.ListTimeFreq))
        finally:
            data.Dispose()
    return dict(minC=plots[0][1].Minimum.Value,maxC=plots[0][1].Maximum.Value,
                heatFluxWmm2=plots[1][1].Maximum.Value)

def images(plots):
    graphics = ExtAPI.Graphics
    graphics.Camera.SetSpecificViewOrientation(ViewOrientationType.Iso)
    graphics.Camera.SetFit()
    settings = Ansys.Mechanical.Graphics.GraphicsImageExportSettings()
    settings.Width = 1600
    settings.Height = 960
    settings.Background = GraphicsBackgroundType.White
    settings.CurrentGraphicsDisplay = False
    for key, result in plots:
        result.Activate()
        graphics.Camera.SetFit()
        graphics.ExportImage(os.path.join(folder,key+".png"),GraphicsImageExportFormat.PNG,settings)

def solve_study(model, config):
    setup = config["setup"]
    mesh = model.Mesh
    a = model.Analyses[0]
    bonded_contacts(model,config["contacts"])
    for i,local in enumerate(config["mesh"]["local"]):
        sizing = mesh.AddSizing()
        sizing.Location = select(local["scope"],"Sizing "+str(i+1))
        sizing.ElementSize = quantity(local["sizeMm"],"mm")
    plots,reaction = configure(a,setup)
    save_json("scopes.json",selections)
    results = []
    for size in config["mesh"]["sizesMm"]:
        progress("Meshing at "+str(size)+" mm")
        if results:
            mesh.ClearGeneratedData()
        mesh.ElementSize = quantity(size,"mm")
        mesh.GenerateMesh()
        if mesh.Elements < 1 or mesh.Nodes < 1:
            raise ValueError("Empty mesh")
        if mesh.Elements > 500000:
            raise ValueError("More than 500000 elements, increase mesh size")
        progress("Solving "+str(mesh.Elements)+" elements")
        a.Solution.Solve(True)
        row = extract(a,setup["type"],plots,reaction)
        row.update(sizeMm=size,nodes=mesh.Nodes,elements=mesh.Elements)
        results.append(row)
        save_json("results.json",results)
    progress("Exporting images")
    images(plots)
    save_json("messages.json",[dict(severity=str(m.Severity),message=m.DisplayString) for m in ExtAPI.Application.Messages])

try:
    ExtAPI.Application.ActiveUnitSystem = MechanicalUnitSystem.StandardNMM
    model_mcp = ExtAPI.DataModel.Project.Model
    config_mcp = json.load(open(os.path.join(folder,"study.json")))
    selections = {}
    bodies_mcp = list(model_mcp.Geometry.GetChildren(DataModelObjectCategory.Body,True))
    if "material" in config_mcp:
        for body_mcp in bodies_mcp:
            body_mcp.Material = "MCP Solid"
            if body_mcp.Material != "MCP Solid":
                raise ValueError("Material assignment failed")
    inventory = catalog(bodies_mcp)
    save_json("geometry.json",inventory)
    if "setup" in config_mcp:
        solve_study(model_mcp,config_mcp)
    progress("Mechanical complete")
    save_json("done.json",True)
except:
    with open(os.path.join(folder,"failure.txt"),"wb") as err_mcp:
        err_mcp.write(traceback.format_exc().encode("utf-8","replace"))

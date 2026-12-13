Option Strict Off
Imports System
Imports System.IO
Imports NXOpen
Imports NXOpen.UF

Module Elbow
    Public Sub Main()
        Dim folder As String = Environment.GetEnvironmentVariable("MCP_RUN_DIR")
        Try
            Dim nx As Session = Session.GetSession()
            Dim uf As UFSession = UFSession.GetUFSession()
            Dim src As String = Path.Combine(folder, "elbow.prt")
            Dim p As Part
            If File.Exists(Path.Combine(folder,"input.prt")) Then
                src = Path.Combine(folder,"input.prt")
                Dim loaded As PartLoadStatus = Nothing
                p = nx.Parts.OpenDisplay(src,loaded)
                loaded.Dispose()
                If p.PartUnits <> Part.Units.Millimeters Then Throw New Exception("Expected a millimeter part")
            Else
                p = nx.Parts.NewDisplay(src, Part.Units.Millimeters)
                Dim a As Line = p.Curves.CreateLine(New Point3d(0,0,0),New Point3d(100,0,0))
                Dim arc As NXOpen.Arc = p.Curves.CreateArc(New Point3d(100,40,0),New Vector3d(0,-1,0),New Vector3d(1,0,0),40.0,0.0,Math.PI/2)
                Dim b As Line = p.Curves.CreateLine(New Point3d(140,40,0),New Point3d(140,240,0))
                Dim features() As Tag = Nothing
                uf.Modl.CreateTube(New Tag(){a.Tag,arc.Tag,b.Tag},New String(){"24","20"}, FeatureSigns.Nullsign, features)
                a.Blank()
                b.Blank()
                arc.Blank()
                p.ModelingViews.WorkView.Orient(View.Canned.Isometric,View.ScaleAdjustment.Fit)
                Using saved As PartSaveStatus = p.Save(BasePart.SaveComponents.False, BasePart.CloseAfterSave.False)
                    If saved.NumberUnsavedParts>0 Then Throw New Exception("Could not save elbow")
                End Using
            End If
            Dim writer As Step214Creator = nx.DexManager.CreateStep214Creator()
            writer.SettingsFile = Path.Combine(Environment.GetEnvironmentVariable("UGII_BASE_DIR"),"STEP214UG","ugstep214.def")
            writer.ExportFrom = Step214Creator.ExportFromOption.ExistingPart
            writer.ExportSelectionBlock.SelectionScope = ObjectSelector.Scope.EntirePart
            writer.LayerMask = "1-256"
            writer.FileSaveFlag = False
            writer.InputFile = src
            writer.OutputFile = Path.Combine(folder, "pipe.step")
            writer.ObjectTypes.Solids = True
            writer.ProcessHoldFlag = True
            writer.Commit()
            writer.Destroy()
        Catch ex As Exception
            File.WriteAllText(Path.Combine(folder, "failure.txt"),ex.ToString())
        End Try
    End Sub
End Module

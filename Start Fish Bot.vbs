Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
here = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = here
pyw = here & "\.venv\Scripts\pythonw.exe"

If Not fso.FileExists(pyw) Then
    sh.Run """" & here & "\Setup.bat""", 1, True
End If

If fso.FileExists(pyw) Then
    If Not fso.FolderExists(here & "\logs") Then fso.CreateFolder here & "\logs"
    errlog = here & "\logs\error.log"
    code = sh.Run("cmd /c """"" & pyw & """ run.py 2> """ & errlog & """""", 0, True)
    If code <> 0 Then
        msg = ""
        If fso.FileExists(errlog) Then
            Set f = fso.OpenTextFile(errlog, 1)
            If Not f.AtEndOfStream Then msg = f.ReadAll
            f.Close
        End If
        MsgBox "Fish Bot closed with an error. If it keeps happening, report it at github.com/MiyuMoriMoriyu/vrc-autofish/issues with a screenshot of this." & vbCrLf & vbCrLf & Right(msg, 1500), vbExclamation, "Fish Bot"
    End If
End If

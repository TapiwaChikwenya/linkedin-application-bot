' Start the background host with no console, then open the operator page.
' Closing the browser does not stop scheduled runs.
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
root = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = root & "\.venv\Scripts\pythonw.exe"
If Not fso.FileExists(pythonw) Then
  MsgBox "Missing .venv. From this folder run: python -m venv .venv && .venv\Scripts\python.exe -m pip install -e "".[dev]""", 16, "Easy Apply"
  WScript.Quit 1
End If
shell.CurrentDirectory = root
code = shell.Run("""" & pythonw & """ -m linkedin_easy_apply --dashboard", 0, True)
WScript.Quit code

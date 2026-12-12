Unicode True
Name "MixMaster Development Setup"
OutFile "MixMaster-Development-Setup.exe"
InstallDir "$LOCALAPPDATA\MixMaster\Program"
RequestExecutionLevel user
Page directory
Page instfiles
Section
    SetOutPath "$INSTDIR"
    File "..\*.py"
    File "..\*.bat"
    File "..\*.md"
    File "..\requirements.txt"
    File "..\index.html"
    File "..\guest.html"
    File /r "..\static"
    CreateDirectory "$SMPROGRAMS\MixMaster"
    CreateShortCut "$SMPROGRAMS\MixMaster\Install dependencies.lnk" "$INSTDIR\install-windows.bat"
    CreateShortCut "$SMPROGRAMS\MixMaster\Start MixMaster.lnk" "$INSTDIR\start-windows.bat"
    WriteUninstaller "$INSTDIR\Uninstall.exe"
SectionEnd
Section "Uninstall"
    Delete "$SMPROGRAMS\MixMaster\Install dependencies.lnk"
    Delete "$SMPROGRAMS\MixMaster\Start MixMaster.lnk"
    RMDir "$SMPROGRAMS\MixMaster"
    Delete "$INSTDIR\*.py"
    Delete "$INSTDIR\*.bat"
    Delete "$INSTDIR\*.md"
    Delete "$INSTDIR\requirements.txt"
    Delete "$INSTDIR\index.html"
    Delete "$INSTDIR\guest.html"
    Delete "$INSTDIR\static\decks.js"
    Delete "$INSTDIR\static\performance.js"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR\static"
    RMDir "$INSTDIR"
SectionEnd

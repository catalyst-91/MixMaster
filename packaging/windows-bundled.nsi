Unicode True
Name "MixMaster"
OutFile "..\dist\MixMaster-Windows-Setup.exe"
InstallDir "$LOCALAPPDATA\MixMaster\Application"
RequestExecutionLevel user
Page directory
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Section
    SetOutPath "$INSTDIR"
    File /r "..\dist\bundled\MixMaster\*"
    CreateDirectory "$SMPROGRAMS\MixMaster"
    CreateShortCut "$SMPROGRAMS\MixMaster\MixMaster.lnk" "$INSTDIR\MixMaster.exe"
    WriteUninstaller "$INSTDIR\Uninstall-MixMaster.exe"
SectionEnd

Section "Uninstall"
    Delete "$SMPROGRAMS\MixMaster\MixMaster.lnk"
    RMDir "$SMPROGRAMS\MixMaster"
    RMDir /r "$INSTDIR\_internal"
    Delete "$INSTDIR\MixMaster.exe"
    Delete "$INSTDIR\Uninstall-MixMaster.exe"
    RMDir "$INSTDIR"
SectionEnd

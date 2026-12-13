. "$PSScriptRoot\environment.ps1"
$env:STUDIO_PROPERTIES = 'H:\BubbleTreehouseDev\studio.properties'
Start-Process -FilePath 'H:\BubbleTreehouseDev\android-studio\bin\studio64.exe' -ArgumentList 'H:\BubbleTreehouse\android' -WindowStyle Normal

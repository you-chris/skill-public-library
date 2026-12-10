# Renders a pptx to one PNG per slide so Claude can look at what it built.
# Safe to run while PowerPoint is open: opens the file read-only with no window,
# closes only that file, and quits PowerPoint only if this script started it.
# Windows + PowerPoint only for now; a cross-platform render.py (Mac PowerPoint, LibreOffice) is next.
# Usage: powershell -File <kit>/tools/render.ps1 -File "<workspace>/working/my-talk/deck.pptx" [-Slides 3,5] [-Width 1280]
# Output: a renders/ folder next to the deck (slide-1.png, slide-2.png, ...)
# -Slides re-renders only those slides and leaves the other PNGs in place (saves time and tokens).
# -Width is the long side in px; 1280 is enough to catch overflow, go higher only to inspect detail.
param([Parameter(Mandatory)][string]$File, [string]$OutDir, [string]$Slides, [int]$Width = 1280)
# -File passes "2,19" as one string, so parse the list here
$sel = @(); if ($Slides) { $sel = @($Slides -split '[,\s]+' | Where-Object { $_ } | ForEach-Object { [int]$_ }) }
$ErrorActionPreference = "Stop"
# Relative paths are relative to the current folder
if (-not [IO.Path]::IsPathRooted($File)) { $File = Join-Path (Get-Location) $File }
if (-not $OutDir) { $OutDir = Join-Path (Split-Path -Parent $File) "renders" }
elseif (-not [IO.Path]::IsPathRooted($OutDir)) { $OutDir = Join-Path (Get-Location) $OutDir }
if (-not (Test-Path $File)) { throw "No deck at $File" }
$deck = (Resolve-Path $File).Path
New-Item -ItemType Directory -Force $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path
if ($sel.Count -eq 0) { Get-ChildItem $OutDir -Filter "slide-*.png" | Remove-Item }
$wasRunning = [bool](Get-Process POWERPNT -ErrorAction SilentlyContinue)
$pp = New-Object -ComObject PowerPoint.Application
$p = $pp.Presentations.Open($deck, $true, $false, $false)
# Long side $Width px, short side from the page's own shape (portrait figure pages render tall, not squashed)
$sw = $p.PageSetup.SlideWidth; $sh = $p.PageSetup.SlideHeight
if ($sw -ge $sh) { $pw = $Width; $ph = [int]($Width * $sh / $sw) } else { $ph = $Width; $pw = [int]($Width * $sw / $sh) }
$n = 0; $i = 1
foreach ($sl in $p.Slides) {
    if ($sel.Count -eq 0 -or $sel -contains $i) { $sl.Export("$OutDir\slide-$i.png", "PNG", $pw, $ph); $n++ }
    $i++
}
$p.Close()
if (-not $wasRunning) { $pp.Quit() }
"rendered $n of $($i-1) slides to $OutDir"

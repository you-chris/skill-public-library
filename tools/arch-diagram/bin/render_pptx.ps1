# Renders a .pptx to one PNG per slide through PowerPoint, so the built slide can be looked at.
# Safe while PowerPoint is open: opens the file read-only with no window, never closes a deck the user
# has open, and quits PowerPoint only if this script started it.
# Usage: powershell -File render_pptx.ps1 -File "<deck.pptx>" [-OutDir "<folder>"]
param([Parameter(Mandatory)][string]$File, [string]$OutDir)
$ErrorActionPreference = "Stop"
if (-not (Test-Path $File)) { throw "No deck at $File" }
$deck = (Resolve-Path $File).Path
if (-not $OutDir) { $OutDir = Join-Path (Split-Path -Parent $deck) "renders" }
New-Item -ItemType Directory -Force $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path
Get-ChildItem $OutDir -Filter "slide-*.png" | Remove-Item
$wasRunning = [bool](Get-Process POWERPNT -ErrorAction SilentlyContinue)
$pp = New-Object -ComObject PowerPoint.Application
$open = $null
foreach ($x in $pp.Presentations) { if ($x.FullName -ieq $deck) { $open = $x } }
if ($open) { $p = $open } else { $p = $pp.Presentations.Open($deck, $true, $false, $false) }
$sw = $p.PageSetup.SlideWidth; $sh = $p.PageSetup.SlideHeight
$pw = 1600; $ph = [int](1600 * $sh / $sw)
$i = 1; foreach ($sl in $p.Slides) { $sl.Export("$OutDir\slide-$i.png", "PNG", $pw, $ph); $i++ }
if (-not $open) { $p.Close() }
if (-not $wasRunning) { $pp.Quit() }
"rendered $($i-1) slides to $OutDir"

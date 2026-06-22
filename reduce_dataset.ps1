$trainDir = "D:/for_github/petrocv-platform/fire-smoke_data/train/images"
$validDir = "D:/for_github/petrocv-platform/fire-smoke_data/valid/images"
$testDir = "D:/for_github/petrocv-platform/fire-smoke_data/test/images"

# Keep ~400 train images (from 6193 - ~15x reduction)
$trainFiles = Get-ChildItem $trainDir -File
$trainFiles | Select-Object -Skip 400 | Remove-Item -Force
Write-Host "Train remaining: $((Get-ChildItem $trainDir -File).Count)"

# Also delete corresponding labels
$trainLabelDir = "D:/for_github/petrocv-platform/fire-smoke_data/train/labels"
if (Test-Path $trainLabelDir) {
    $keptImages = Get-ChildItem $trainDir -File
    $keptNames = $keptImages | ForEach-Object { $_.BaseName }
    Get-ChildItem $trainLabelDir -File | ForEach-Object {
        if ($_.BaseName -notin $keptNames) {
            Remove-Item $_.FullName -Force
        }
    }
    Write-Host "Train labels remaining: $((Get-ChildItem $trainLabelDir -File).Count)"
}

# Keep ~100 valid images (from 1680)
$validFiles = Get-ChildItem $validDir -File
$validFiles | Select-Object -Skip 100 | Remove-Item -Force
Write-Host "Valid remaining: $((Get-ChildItem $validDir -File).Count)"

# Clean valid labels
$validLabelDir = "D:/for_github/petrocv-platform/fire-smoke_data/valid/labels"
if (Test-Path $validLabelDir) {
    $keptImages = Get-ChildItem $validDir -File
    $keptNames = $keptImages | ForEach-Object { $_.BaseName }
    Get-ChildItem $validLabelDir -File | ForEach-Object {
        if ($_.BaseName -notin $keptNames) {
            Remove-Item $_.FullName -Force
        }
    }
    Write-Host "Valid labels remaining: $((Get-ChildItem $validLabelDir -File).Count)"
}

# Keep ~100 test images (from 1137)
$testFiles = Get-ChildItem $testDir -File
$testFiles | Select-Object -Skip 100 | Remove-Item -Force
Write-Host "Test remaining: $((Get-ChildItem $testDir -File).Count)"

# Clean test labels
$testLabelDir = "D:/for_github/petrocv-platform/fire-smoke_data/test/labels"
if (Test-Path $testLabelDir) {
    $keptImages = Get-ChildItem $testDir -File
    $keptNames = $keptImages | ForEach-Object { $_.BaseName }
    Get-ChildItem $testLabelDir -File | ForEach-Object {
        if ($_.BaseName -notin $keptNames) {
            Remove-Item $_.FullName -Force
        }
    }
    Write-Host "Test labels remaining: $((Get-ChildItem $testLabelDir -File).Count)"
}

Write-Host "Done! Dataset reduced."

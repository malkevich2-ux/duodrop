# Создаёт или удаляет правило брандмауэра Windows для DuoDrop.
#
# Запуск (PowerShell от имени администратора):
#     powershell -ExecutionPolicy Bypass -File .\setup_firewall.ps1
#     powershell -ExecutionPolicy Bypass -File .\setup_firewall.ps1 -Remove
#
# Параметры:
#     -Port      порт программы (по умолчанию 8765)
#     -Program   путь к исполняемому файлу; если не указан, берётся
#                DuoDrop.exe рядом со скриптом, иначе python.exe
#     -Remove    удалить правило вместо создания

param(
    [int]$Port = 8765,
    [int]$PortCount = 30,
    [string]$Program = "",
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'
$RuleName = "DuoDrop (обмен файлами с телефоном)"
# Старые правила от прежних версий программы — убираем.
$LegacyRuleNames = @(
    "Photodrop (приём фото с телефона)",
    "Photodrop (порт 8765)"
)
$PortEnd = $Port + $PortCount - 1

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not $isAdmin) {
    Write-Host "Нужны права администратора." -ForegroundColor Red
    Write-Host "Запустите PowerShell от имени администратора и повторите." -ForegroundColor Yellow
    exit 1
}

foreach ($name in @($RuleName) + $LegacyRuleNames) {
    Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
}

if ($Remove) {
    Write-Host "Правило «$RuleName» удалено." -ForegroundColor Green
    exit 0
}

if ([string]::IsNullOrEmpty($Program)) {
    $Program = ""
    $sideCar = Join-Path $PSScriptRoot "DuoDrop.exe"
    if (Test-Path $sideCar) {
        $Program = $sideCar
    }
}

if ([string]::IsNullOrEmpty($Program)) {
    # Без привязки к файлу: правило работает и для python, и для собранного
    # .exe, и при запуске из ярлыка.
    New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort "$Port-$PortEnd" -Profile Any | Out-Null
    Write-Host "Правило создано:" -ForegroundColor Green
    Write-Host "  имя:  $RuleName"
    Write-Host "  порты: $Port - $PortEnd"
    Write-Host ""
    Write-Host "Теперь телефон в той же сети сможет подключиться." -ForegroundColor Green
    exit 0
}

New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort "$Port-$PortEnd" -Program $Program -Profile Any | Out-Null

Write-Host "Правило создано:" -ForegroundColor Green
Write-Host "  имя:       $RuleName"
Write-Host "  порты:     $Port - $PortEnd"
Write-Host "  программа: $Program"
Write-Host ""
Write-Host "Теперь телефон в той же сети сможет подключиться." -ForegroundColor Green

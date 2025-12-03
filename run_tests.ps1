Param()
# Executa os testes a partir do Windows usando WSL quando disponível.
# Uso: abra PowerShell, vá para a raiz do projeto e rode:
#   .\run_tests.ps1

$pwdWin = (Get-Location).Path

# detecta WSL
$wslCmd = Get-Command wsl -ErrorAction SilentlyContinue
if ($wslCmd) {
    Write-Output "WSL detectado. Tentando converter caminho para WSL usando wslpath..."
    $wslPath = $null
    $code = 1
    try {
        $wslPath = & wsl wslpath -a "$pwdWin" 2>$null
        $code = $LASTEXITCODE
    } catch {
        $wslPath = $null
        $code = 1
    }

    if ([string]::IsNullOrEmpty($wslPath) -or $code -ne 0 -or $wslPath -match "wslpath:") {
        Write-Output "wslpath falhou ou retornou valor inesperado. Aplicando conversão manual para /mnt/... "
        if ($pwdWin -match '^[A-Za-z]:\\') {
            $drive = $pwdWin.Substring(0,1).ToLower()
            $rest = $pwdWin.Substring(2) -replace '\\','/'
            $wslPath = "/mnt/$drive/$rest"
        } else {
            # caminho não padrão: apenas troca barras
            $wslPath = $pwdWin -replace '\\','/'
        }
    } else {
        # remove possíveis quebras de linha
        $wslPath = $wslPath.Trim()
    }

    if ([string]::IsNullOrEmpty($wslPath)) {
        Write-Error "Falha ao obter caminho WSL. Execute manualmente: wsl bash -lc 'cd <projeto> && ./run_tests.sh'"
        exit 1
    }

    # construir comando de forma segura: usar aspas duplas em torno do caminho WSL dentro do comando bash
    $bashCmd = "cd `"$wslPath`"; chmod +x ./run_tests.sh; ./run_tests.sh"

    Write-Output "Executando ./run_tests.sh dentro do WSL em: $wslPath"
    & wsl bash -lc $bashCmd
    exit $LASTEXITCODE
} else {
    Write-Output "WSL não encontrado."
    Write-Output "Opções para rodar os testes no Windows:"
    Write-Output "  1) Instale WSL2 e execute: wsl bash -lc 'cd <caminho-projeto> && ./run_tests.sh'"
    Write-Output "  2) Abra Git Bash/WSL e execute na raiz do projeto: ./run_tests.sh"
    Write-Output "  3) Se preferir PowerShell nativo, execute os passos manualmente (requer bash/interop):"
    Write-Output "     - docker-compose up -d --build"
    Write-Output "     - executar o conteúdo de tests/run_scenarios.sh (requere bash/netem dentro dos containers)"
    exit 2
}

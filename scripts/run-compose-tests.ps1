$ErrorActionPreference = 'Stop'
docker compose --profile test up --build --abort-on-container-exit --exit-code-from tester tester
$exitCode = $LASTEXITCODE
docker compose down --volumes --remove-orphans
exit $exitCode

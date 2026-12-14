# start the bridge
Start-Process -FilePath "uv" `
    -ArgumentList "run", "--env-file", ".env", "uvicorn", "--port", "8000" `
    -WorkingDirectory "$PSScriptRoot\bridge" -NoNewWindow

#start the tunnel and tell the deployed worker its new address

$cloudflared = "C:\Program Files (x86)\cloudflared\cloudflared.exe"
$metrics = "127.0.0.1:20241"

# 1. start the tunnel in this window
$tunnel = Start-Process -FilePath $cloudflared `
    -ArgumentList "tunnel", "--url", "http://localhost:8000", "--metrics", $metrics `
    -NoNewWindow -Passthru

#2. Ask cloudflare for its address until it has one
$hostname = ""
while (-not $hostname) {
    if ($tunnel.HasExited) { throw "cloudflared stopped before giving an address."}
    Start-Sleep -Seconds 1
    try {
        $hostname = (Invoke-RestMethod "http://$metrics/quicktunnel").hostname
    } catch {
        # cloudflare is still starting
    }
}
$url = "https://$hostname"
Write-Host "Tunnel address: $url"

# Give the address to the deployed worker
Push-Location "$PSScriptRoot\worker"
$url | npx wrangler secret put BRIDGE_URL
$updated = ($LASTEXITCODE -eq 0)
Pop-Location

# Keep running until the tunnel stops
if ($updated) {
    Write-Host "Worker updated. Press Ctrl+C to stop the tunnel"
} else {
    Write-Host "Tunnel is running, but the worker was not updated. see the error above"
}
Wait-Process -Id $tunnel.Id

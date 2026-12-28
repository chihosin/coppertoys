# Run the same stable installer as the direct GitHub command in the guide.
Invoke-RestMethod -Uri 'https://github.com/chihosin/coppertoys/releases/latest/download/install.ps1' -ErrorAction Stop | Invoke-Expression

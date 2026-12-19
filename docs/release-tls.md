# Linux release certificates

The frozen binary uses the host trust store. If the OpenSSL default CA
file from the build distribution is absent, the startup hook looks for a
system bundle on the running distribution. Install `ca-certificates`.
Explicit `SSL_CERT_FILE` or `SSL_CERT_DIR` settings take precedence.
Certificate and hostname verification remain enabled.

For v0.1.0 on Arch, run `SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt ./ser-cli-linux-x86_64`.
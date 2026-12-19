"""Use the host's CA bundle when frozen OpenSSL points at a missing file."""

import os
import ssl

if (
    "SSL_CERT_FILE" not in os.environ
    and "SSL_CERT_DIR" not in os.environ
    and not ssl.get_default_verify_paths().cafile
):
    for bundle in (
        "/etc/ssl/certs/ca-certificates.crt",
        "/etc/pki/tls/certs/ca-bundle.crt",
        "/etc/ssl/ca-bundle.pem",
        "/etc/ssl/cert.pem",
    ):
        if os.path.isfile(bundle) and os.access(bundle, os.R_OK):
            os.environ["SSL_CERT_FILE"] = bundle
            break

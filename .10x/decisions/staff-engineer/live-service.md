# Live service: standards
- Plain SQL with bound parameters. Each public function takes a connection and a shop id.
- Errors: JSON `{"detail": text, "code": word}` with wording a cashier can act on.
- Browser: ES modules, `textContent` only, no inline scripts or styles, no third-party hosts.
- Dependencies pinned. jsQR 1.4.0 (Apache-2.0) is served from our own files.

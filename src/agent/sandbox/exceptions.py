class SandboxError(Exception):
    pass


class SandboxNotReadyError(SandboxError):
    pass


class SandboxTimeoutError(SandboxError):
    pass


class SandboxAuthError(SandboxError):
    pass

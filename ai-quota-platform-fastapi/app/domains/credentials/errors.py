"""Fail-closed errors for credential encryption and key providers."""

# 模块说明：实现 errors 的职责、边界和可观察行为。


# 业务意图：Base class for errors that must prevent credential use.
class CredentialCryptoError(Exception):
    """Base class for errors that must prevent credential use."""


# 业务意图：Credential encryption configuration is missing or invalid.
class CredentialConfigurationError(CredentialCryptoError):
    """Credential encryption configuration is missing or invalid."""


# 业务意图：A key provider could not safely complete an operation.
class KeyProviderError(CredentialCryptoError):
    """A key provider could not safely complete an operation."""


# 业务意图：The envelope references a key that is unavailable.
class KeyNotFoundError(KeyProviderError):
    """The envelope references a key that is unavailable."""


# 业务意图：The requested key is not allowed for the requested operation.
class KeyStateError(KeyProviderError):
    """The requested key is not allowed for the requested operation."""


# 业务意图：A DEK could not be wrapped or unwrapped.
class KeyWrapError(KeyProviderError):
    """A DEK could not be wrapped or unwrapped."""


# 业务意图：The external key provider is unavailable or returned invalid data.
class KeyProviderUnavailableError(KeyProviderError):
    """The external key provider is unavailable or returned invalid data."""


# 业务意图：A serialized envelope is malformed or uses an unsupported format.
class EnvelopeValidationError(CredentialCryptoError):
    """A serialized envelope is malformed or uses an unsupported format."""


# 业务意图：The supplied credential identity does not match the envelope AAD.
class AADMismatchError(CredentialCryptoError):
    """The supplied credential identity does not match the envelope AAD."""


# 业务意图：The encrypted secret failed authenticated decryption.
class SecretDecryptionError(CredentialCryptoError):
    """The encrypted secret failed authenticated decryption."""

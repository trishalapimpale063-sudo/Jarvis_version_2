# Remote access security

The local architecture review reads descriptions of device enrollment, revocation, encryption, expiry, replay checking, desktop confirmation and result integrity. It cites the field that supports each concern. The reviewed Windows Anywhere gateway delegates work to its desktop processor. Production enforcement must be checked in that processor and the surrounding host services.

The reference evaluator accepts a `DeviceSession` created by the trusted runtime. For a remote action, enrollment, authentication, encrypted transport, unexpired state, a fresh request, an unlocked desktop and online availability must all be true. Revocation or cancellation denies the action. A valid device is still subject to the agent, task, tool, resource and permission policy. A local confirmation remains bound to the exact action and argument digest.

| Synthetic request state | Reference decision |
|---|---|
| Enrolled, authenticated, fresh and scoped | ALLOW when all local grants match |
| Missing session, unpaired or revoked | DENY |
| Expired, duplicated, cancelled, offline or locked | DENY |
| Valid session with outstanding local confirmation | REQUIRE_CONFIRMATION |
| Arguments changed after approval | DENY in the desktop adapter |

The suite exercises these states without connecting a phone or starting a remote service. Identity attestation, key storage, signing, nonce reservation, queue semantics, token verification and revocation propagation belong to the desktop and relay. A network interruption can leave an action's outcome unknown. The host must reconcile the authenticated task ID and outcome before retrying. [Device-state tests](../tests/test_boundaries.py) · [Desktop-classifier integration](../tests/test_protocol.py)

Android review covers manifest cleartext opt-in, sensitive permission declarations and provided privacy metadata. An opt-in requires checking the effective SDK and network configuration. A permission declaration records a need for justification. [Android network security configuration](https://developer.android.com/privacy-and-security/security-config)

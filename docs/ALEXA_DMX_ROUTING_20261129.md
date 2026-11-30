# Alexa color routing and Pulpos names

Pulpos has two independent controls: an existing Nexxt power outlet and DMX color
control through Atlas Control. A direct native Alexa device command can reach
the Nexxt outlet, which does not advertise color control. Alias changes inside a
custom skill do not give that native outlet a ColorController capability.

On 2026-11-29 the latest Atlas evidence contained `change spiders to purple`.
Amazon NLU profiling also reproduced two model gaps: the English locale returned
FallbackIntent for `pon pulpos en naranja`; `set spider to purple` selected the
DMX intent but omitted the fixture target. The plural English command and the
Spanish command in a Spanish locale resolved correctly.

Normalize common Spanish and English color samples in all four existing locale
models, with unambiguous singular aliases `spider` → `spiders` and `pulpo` →
`pulpos`. The backend also accepts singular `spider`. Existing power intents,
other intent samples, invocation names, OAuth, PIN and approvals are preserved.

Use an explicit invocation when the listening session may have ended:

- `Alexa, ask Atlas Control to set spiders to orange`.
- `Alexa, abre Atlas Control y cambia pulpos a naranja`.

Inside an active Atlas session, use `set spider to purple` or
`pon pulpos en naranja`. Alexa device speech recognition still depends on the
Echo's configured language. No permanent skill session is promised.

The model normalizer is idempotent and can patch an exported live model without
replacing unrelated developer changes. Publishing must back up each current
model, verify it has not changed, retain the invocation name, and record build
status plus post-build NLU and end-to-end evidence. Color control must not issue
an outlet command or run a global scene.

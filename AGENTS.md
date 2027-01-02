# Working in this repository

Home Assistant custom integration for **Swiss Post** parcel tracking.
Distributed via the Marketplace; not part of HA core. One carrier in the
[ha-parcel-integrations](https://github.com/ha-parcel-integrations) suite,
**generated from ha-carrier-template** — everything outside *Carrier-specific
notes* is suite-wide; when in doubt check the template or a sibling repo.
No DTO layer.

## Shared conventions — fetch when relevant

Suite-wide rules live in
[`.github/CONVENTIONS.md`](https://github.com/ha-parcel-integrations/.github/blob/main/CONVENTIONS.md)
and are **not** repeated here. Don't fetch it every session — fetch it **before**
you act in one of these areas:

| Before you … | Fetch `CONVENTIONS.md` § |
|---|---|
| touch entities, sensors, config/options flow, coordinator, diagnostics, translations | *Home Assistant developer docs* (its table points on to the canonical HA page — don't rely on memory) |
| add/rename a parcel field, a `ParcelStatus`, or a bus event; change the sort/first-refresh; touch unmapped-status logging | *Parcel contract* — exact key set, units, sort, events + suppression; `test_parcels.py::test_normalize_publishes_exactly_the_canonical_keys` guards the key set |
| ship anything that rests on unconfirmed data | *Unconfirmed data* — one-shot WARNINGs for every guessed shape/code |
| consider "fixing" a lint/pattern the skill flags (poll interval, inline client, sync requests) | *Deliberate skill divergences* — likely intentional, don't re-flag |
| commit, bump, tag, release, or write release notes; add a feature without a test | *Workflow / Commits / Versioning / Testing* |

**Structure, options flow, dynamic polling and module layout are suite-wide**
and identical in every carrier — the authoritative spec is
[`ha-carrier-template/scaffold/AGENTS.md`](https://github.com/ha-parcel-integrations/ha-carrier-template/blob/main/scaffold/AGENTS.md).
Where this repo diverges from it, that is recorded below under
*Divergences from the scaffold*.

**Suite-wide tripwires, kept inline on purpose:**
- **First refresh in `__init__.py`, before `async_forward_entry_setups`** — from
  a forwarded platform HA can't catch `ConfigEntryNotReady` and half-sets-up the
  entry. Runtime-only; tests don't catch a regression.
- **Setup stale-entity sweep is scoped to `domain == "sensor"` and skips
  `non_parcel_unique_ids`** — else it deletes the refresh button / the
  summary+diagnostic sensors. Add a new non-parcel sensor's unique_id to the set.
- **Per-parcel sensors are removed by the summary sensor** via
  `entity_registry.async_remove` (self-removal races and leaves ghosts).

## Carrier-specific notes

API mechanics (both endpoints, the handshake, the payload map, the status
vocabulary, the traps) live in `carrier-research/swiss-post/api/` in the private
research repo — **not** here and not in a local `docs/api/`. What follows is
integration-side only.

**Both sources read the same record (since 2026-12, #25).** Swiss Post removed
the `service.post.ch/ekp-web` application the tracking hub used, so a tracking
hub now calls the app backend's anonymous `search` — the same call an account
hub makes for enrichment. It needs only an `x-device-id` (a `uuid5` of the
entry id, so stable without storage), no session and no bearer, so it runs on
HA's shared client session. `tracking/parcels.overview_from_detail` rebuilds
the overview fields the record lacks (`mailpieceStatusType` and `isComplete`
from `mailpieceStatus`, `statusTimestamp` from its `timestamp` or the newest
event) and hands off to `account/parcels.normalize_account_parcel`, so every
mapping decision below under *Account-source traps* applies to tracking
parcels too. Keep it one mapper.

**Not found is `404`, or `200` without `detail`.** An unknown code can answer
`200` with an `overviewElements` placeholder (`NOT_YET_SENT`,
`singleResultNoInfo: true`); that is treated as not found, not as a registered
parcel. Either returns `None`, which the coordinator turns into the cached
payload or a pending placeholder, so a parcel never silently disappears.

**The history option means different things per source, deliberately.** On a
tracking hub the timeline, weight and dimensions all arrive with the one
lookup, so `include_history` only decides whether `history` is published. On
an account hub they come from a per-parcel enrichment call the inbox does not
need, so `account_details` buys all three and the options page shows only that
one — two switches would misrepresent what the extra requests pay for.

**There is no out-for-delivery status.** The app vocabulary goes from
`ON_GOING_DELIVERY` (`in_transit`) straight to `DELIVERED`, so the hot polling
tier never triggers on either source. Do not infer it from event titles.

**The `awaiting_pickup` sensor exists because the record reaches
`ParcelStatus.AT_PICKUP_POINT`** (`WAITING_FOR_PICKUP`, read from the app's own
enum and naming the office via `deliveryAddress.pickupOffice`). It gates on the
status alone. The `en_route_to_pickup_point` sensor counts active parcels with
`pickup` true that are not yet at the point (not `at_pickup_point`, not
`returning`).

## Two sources: `tracking/` and `account/`

The repo follows the suite's multi-source layout. The
domain root holds only dispatch and the shared presentation layer; each source
package owns its client, coordinator and normaliser:

- `tracking/` — the public keyless lookup (above). Entries created before the
  split carry no `CONF_SOURCE` and are treated as tracking hubs, so no options
  migration was needed.
- `account/` — the SwissID-authenticated app backend (`mobserv`). Discovers the
  logged-in user's parcels; no tracking codes.

`parcels.py` in the root holds only **source-agnostic** pure helpers
(`parse_iso`, `epoch_ms_to_iso`, `format_dimensions`, `sort_parcels_by_ts`,
`apply_delivered_filter`, `warn_once`) and `events.py` holds the one bus-event
contract both coordinators fire, so the two sources cannot drift apart on either.

**`single_config_entry` was deliberately removed** from the manifest: an account
hub and a tracking hub must be able to coexist.

**The two coordinators publish different shapes, on purpose.** Tracking returns
a plain active list plus a `delivered` attribute; the account inbox returns a
four-way dict (`incoming_active` / `incoming_delivered` / `outgoing_active` /
`outgoing_delivered`). `sensor._bucket()` hides that from the entities — read
buckets through it, never `coordinator.data` directly.

### Account-source traps

- **The bearer is the JWT `id_token`, not the opaque `access_token`.** The inbox
  rejects the access token as `"Malformed token"`. It also wants any
  `x-device-id` UUID (generated once per entry).
- **A multi-profile SwissID is refused until a Post profile is chosen.** A
  SwissID linked to more than one Post profile (a private *and* a company one,
  #20) is refused on the first inbox call with the response header
  `x-problem-id: KLP_SHOW_PROFILE_CHOOSER` and a body listing the profiles;
  every later call must carry the chosen one as `x-klp-profile`. The client
  picks the **enabled `PRIVATE_USER`** profile — an employee or admin profile is
  a company's inbox, not the household's — persists its id on the entry and
  retries once. `KLP_NO_PRIVATE_USER` (business-only SwissID) and
  `KLP_SHOW_GTC` (terms not accepted in the Post app) are dead ends and say so
  instead of asking for a new login. Only the `profileId` is read from the
  refusal; the rest of the entry describes the person or the company.
  Built from the app's own flow and **not yet confirmed against a real
  multi-profile account** — the status code that carries the refusal is
  unknown, so it is keyed on the header, not on the status.
- **A `401` from the inbox is a token problem; a `403` is not.** The id_token
  is rejected with `401 invalid_token`, which earns one renewal and retry. Only a
  renewal refused with `invalid_grant` asks for a new login (#29); any other
  refusal, and a second `401` right after a renewal, is an `UpdateFailed`. The
  refusal message carries the login's age, because whether SwissID caps a login
  at a fixed age is still unknown. A `403` means the token validated and the account was refused anyway
  (reported for a SwissID linked to a private *and* a business profile, #20) —
  it raises `SwissPostAccountForbidden` and surfaces as `UpdateFailed`, because
  a reauth prompt would walk the user through a login that lands on the same
  refusal. Both carry the RFC 7807 `errorType`/`problemCode` of the body;
  `title`/`detail` are free text that can name the account holder and are never
  logged.
- **The `refresh_token` rotates on every refresh.** `__init__.py` persists the
  new pair to the config entry via a token callback — drop that and the chain is
  lost on the next restart.
- **A dead chain must raise `ConfigEntryAuthFailed` from inside
  `_async_update_data`.** It is the only exception `DataUpdateCoordinator` turns
  into HA's reauth flow; re-raising our own error gets swallowed into
  `ConfigEntryNotReady` and the entry retries a dead chain forever.
- **Letters are imported as parcels** (`mailpieceType == "LETTER"`). The inbox
  reports them with the same element and status enum, and Swiss Post has no
  envelope-scan feature, so there is no separate letter entity —
  same as letter post on a tracking hub (#23).
- **The overview is a summary**: no weight, dimensions or event timeline.
  Those come from a per-parcel enrichment call behind the `account_details`
  option (see below).
- **`isComplete` is not `delivered`.** It means "this parcel is finished", and a
  **returned** parcel is finished too — mapping it to `delivered` filed parcels
  that went back to the sender as delivered. Only `mailpieceStatusType`
  separates the two, so it is the sole source for `delivered`. The side effect
  is deliberate: an unmapped status on a completed parcel now reads
  *undelivered* rather than guessing.
- **The enrichment call is the anonymous `search`, not the authenticated
  `detail`.** Both return the same `MailpieceTrackingDetail` record, but
  `search` is keyed on the tracking number the overview already gives us, has
  been seen answering a real `200`, and carries **no bearer** — so a failed
  enrichment can never cost the entry its token chain. `detail` needs the opaque
  `mailpieceKey` and has only ever been probed returning `404`. Keep
  `dontFollow=true`: without it every poll re-follows the parcel onto this
  device's list.
- **Weight and dimensions arrive as display strings** (`"1.14 kg"`,
  `"40.0 x 25.0 x 15.5 cm"`). Whether they are localised under another
  `Accept-Language` is unprobed, so the parsers accept a decimal comma up front
  and report an unreadable value once (logging its *length*, not the value).
  The three dimensions are sorted before being labelled: their order carries
  no axis meaning (Swiss Post's own web tracker sorted them too).
- **`eventType` is not a status vocabulary** — it read `OTHER` on every event of
  every parcel ever seen, including the delivery itself, so history entries
  keep `status: null`. Anything other than
  `OTHER` fires a one-shot report, because that *would* be mappable.
- **Event coordinates never leave `raw`.** Each enrichment event can carry a
  `location` with latitude/longitude, and the last event of a delivered parcel
  is the user's doorstep. `build_account_history` drops it, and
  `location`/`latitude`/`longitude` are in the diagnostics redaction set.
- **`sender` is `summaryDescription`, on incoming parcels only.** It is the
  app's one-line caption: the sender's name when Swiss Post knows it
  ("AMAZON EU SARL", #17), otherwise the tracking number reformatted with dots,
  which is compared away so a number never shows as a sender. On an outgoing
  parcel the user is the sender, and what the caption then holds is unseen.
- **The planned day is `deliveryAddress.timeRange`, not `statusEndTimestamp`.**
  `timeRange.from` (repeated under `recipientAddress`, the fallback) was seen on
  a real in-flight parcel at midnight Swiss time, matching the planned delivery
  day post.ch shows (#17) — a day-level estimate. It is not mapped on a pickup parcel, where a range
  could be the collection window. `statusEndTimestamp` has still never been
  populated and stays unmapped for the same reason; a populated one on an
  in-flight parcel fires a one-shot report.
- **`deliveryAddress` is read first, the other addresses are the fallback.** The
  current app no longer reads `deliveryAddress`; it uses `recipientAddress` and
  `pickupAddress`. So `receiver` falls back to `recipientAddress` and
  `pickup_point` to `pickupAddress`, then `recipientAddress`. `pickupAddress`
  has not been seen filled, and its `timeRange` is not read: it could be the
  collection window.
- **Removing an account entry revokes its refresh token, best effort**: a
  failure logs one warning and never blocks the removal.
- **The login is browser paste-back, and that is a feature.** SwissID registers
  one redirect URI, built to open the mobile app, so it bounces to a Post app
  page and the code never stays in the address bar — users copy it from the
  network log (`docs/finding-the-redirect-url.md`). Replicating
  SwissID's *native* `api-login` journey was considered and rejected: it only
  works at `qoa1` (password), so anyone with a passkey or enforced 2FA would have
  to weaken their account security. Do not reintroduce it.

## Parcel contract: window, pickup, delivered

- `parcels.py` holds the shared helpers (`planned_window`, `planned_for_status`,
  `is_pickup`); both sources import them. Windows are read in `Europe/Zurich`:
  a day estimate covers the whole day, a lone time runs to 23:59:59.
- `planned_*` are emptied at `at_pickup_point`, `returning` and `delivered`.
- `pickup` is `pickupOffice`, else a status that reached `at_pickup_point`, so
  it stays true once collected. `pickup_point` is the office name.
- `next_delivery` skips a parcel whose window has ended; the calendar shows a
  whole-day window as an all-day event.
- `contents` is the user's own text (`update_contents`, or the optional field on
  `track_parcel`), kept per entry in a `Store` and overlaid on every parcel by
  the coordinators; the carrier fills none. It goes to every loaded entry whose
  `known_codes` holds the code, so `track_parcel`/`untrack_parcel` register with
  a tracking hub only while `update_contents` serves account entries too.
  It titles the calendar event and shows on the `next_delivery` attributes.

## Divergences from the scaffold

Everything not listed here follows the scaffold exactly.

*Dynamic polling* — Swiss Post reports no `out_for_delivery` status, so every
in-flight parcel polls on the mid tier; the hot tier is kept only because it
is suite-wide.

## Running tests

```
python -m pytest tests/ --cov=custom_components.swiss_post
```

Coverage must stay **above 95%** (silver `test-coverage` rule). Run before
committing. A code change updates the README + this file in the same commit;
the API reference lives in the private `carrier-research/swiss-post/api/`,
not in this repo.

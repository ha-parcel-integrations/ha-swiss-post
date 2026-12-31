# API fields

> The `extra` attribute is not in the integration yet. This list shows what it
> will hold.

Every field we know of in the carrier's tracking response, what the integration
uses it for, and whether it is in a parcel's `extra` attribute.

`extra` holds useful details that have no attribute of their own, as the carrier
sends them unless the table says otherwise. A field the carrier leaves empty is
not there. The other fields are left out because the parcel's own attributes
already carry them, because they are personal or secret, or because they only
matter to the carrier itself.

A field the carrier adds later is left out too, and its name is logged once per
restart so it can be given a place here. Missing a field? Open an issue and say
what you want to use it for.

A type is *not confirmed* until we have seen the field in a real response.

The carrier sends different records, so each has its own list:

| List | What it holds |
|---|---|
| [Parcel details](api-fields/detail.md) | The full record of one parcel, for a tracking code or as `detail` on an account parcel |
| [My account](api-fields/account.md) | A parcel found through your account |

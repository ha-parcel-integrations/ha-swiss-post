# API fields: My account

> The `extra` attribute is not in the integration yet. This list shows what it
> will hold.

A parcel from your account is put together from two replies: the account list, and
the details of each parcel.

## The account list

### Top level

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `mailpieceId` | string | no | `barcode`, `url`, `sender` | Already in `barcode` |
| `mailpieceKey` | not confirmed | no | – | An internal id |
| `mailpieceType` | string, such as `PARCEL` or `LETTER` | `mailpiece_type` | – | Whether it is a parcel or a letter |
| `productName` | string, such as `PostPac Economy` | `service_name` | – | The name of the service the parcel travels with |
| `mailpieceStatusType` | string, such as `ON_GOING_DELIVERY` | no | `status`, `raw_status`, `delivered`, `pickup` | Already in `status` |
| `statusTimestamp` | integer, milliseconds | no | `delivered_at` | Already in `delivered_at` |
| `statusEndTimestamp` | not confirmed | no | – | No filled value seen yet |
| `summaryDescription` | string | no | `sender` | The sender name or the tracking number with dots |
| `isComplete` | boolean | no | – | Also true for a returned parcel |
| `userIsSender` | not confirmed | `direction` | – | Whether you sent or receive the parcel |
| `userIsAddressee` | not confirmed | no | – | No real value from the account list seen yet |
| `signatureRequired` | not confirmed | `signature_required` | – | The recipient has to sign |
| `hasOpenImportPayment` | not confirmed | `has_open_import_payment` | – | Whether import charges are still to be paid |
| `openBillingItem` | not confirmed | no | – | No filled value seen yet |
| `proofOfDeliveryImageAvailable` | not confirmed | `proof_of_delivery_image_available` | – | A proof of delivery picture exists |
| `liveTrackingInfo` | not confirmed | no | – | No filled value seen yet |
| `taxCard` | not confirmed | no | – | No filled value seen yet |
| `demoMode` | not confirmed | no | – | Not about the parcel |
| `displayDeliveryAddress` | not confirmed | no | – | Only steers the carrier's own page |
| `isDeletable` | not confirmed | no | – | Only steers the carrier's own page |
| `detail` | not confirmed | no | `weight`, `dimensions`, `history` | The details record, listed separately |

### `deliveryAddress`

An object: where the parcel goes.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `deliveryAddress.location` | not confirmed | no | – | A live or personal position |
| `deliveryAddress.locationName` | not confirmed | no | – | Personal |
| `deliveryAddress.locationPrecision` | string, such as `HOUSE` | no | – | Only steers the carrier's own map |
| `deliveryAddress.address` | not confirmed | no | – | Personal |
| `deliveryAddress.addressType` | string, such as `OTHER` | no | – | The meaning of the values is not known |
| `deliveryAddress.postboxDeliveryStatus` | not confirmed | `postbox_delivery_status` | – | Whether it can go in your postbox |
| `deliveryAddress.pickupOffice` | not confirmed | no | `pickup_point`, `pickup` | Already in `pickup_point` |
| `deliveryAddress.collectionCode` | not confirmed | no | – | Opens something or gives access |

### `deliveryAddress.addressDetail`

An object: the address.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `deliveryAddress.addressDetail.name1` | not confirmed | no | – | Personal |
| `deliveryAddress.addressDetail.name2` | not confirmed | no | – | Personal |
| `deliveryAddress.addressDetail.name3` | not confirmed | no | – | Personal |
| `deliveryAddress.addressDetail.street` | not confirmed | no | – | Personal |
| `deliveryAddress.addressDetail.houseNumber` | not confirmed | no | – | Personal |
| `deliveryAddress.addressDetail.city` | not confirmed | no | `receiver` | Already in `receiver` |
| `deliveryAddress.addressDetail.zip4` | not confirmed | no | `receiver` | Already in `receiver` |
| `deliveryAddress.addressDetail.country` | not confirmed | `destination_country` | – | The country the parcel goes to |

### `deliveryAddress.timeRange`

An object: the planned delivery day.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `deliveryAddress.timeRange.from` | integer, milliseconds | no | `planned_from`, `planned_to` | Already in `planned_from` |
| `deliveryAddress.timeRange.to` | not confirmed | no | `planned_to` | Already in `planned_to` |

### `recipientAddress`

An object: the recipient's address.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `recipientAddress.addressDetail` | not confirmed | no | – | Personal |
| `recipientAddress.pickupOffice` | not confirmed | no | `pickup_point`, `pickup` | Already in `pickup_point` |

### `recipientAddress.timeRange`

An object: the planned delivery day.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `recipientAddress.timeRange.from` | integer, milliseconds | no | `planned_from`, `planned_to` | Already in `planned_from` |
| `recipientAddress.timeRange.to` | not confirmed | no | `planned_to` | Already in `planned_to` |

### `pickupAddress`

An object: the pickup office.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `pickupAddress.pickupOffice` | not confirmed | no | `pickup_point`, `pickup` | Already in `pickup_point` |

## Parcel details

### Top level

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `mailpieceId` | string | no | `barcode`, `url`, `sender` | Already in `barcode` |
| `mailpieceKey` | string | no | – | An internal id |
| `mailpieceType` | string, such as `PARCEL` or `LETTER` | `mailpiece_type` | – | Whether it is a parcel or a letter |
| `summaryDescription` | string | no | `sender` | The sender name or the tracking number with dots |
| `productName` | string, such as `Parcel` | `service_name` | – | The name of the service the parcel travels with |
| `signatureRequired` | boolean | `signature_required` | – | The recipient has to sign |
| `userIsAddressee` | boolean | no | – | Only meaningful when signed in |
| `userIsSender` | boolean | no | – | Only meaningful when signed in |
| `isDeletable` | boolean | no | – | Only steers the carrier's own page |
| `hasOpenImportPayment` | boolean | `has_open_import_payment` | – | Whether import charges are still to be paid |
| `servicesAvailable` | boolean | no | – | Only steers the carrier's own page |
| `canChangeDeliveryTime` | boolean | `can_change_delivery_time` | – | Whether you can still change the delivery time |
| `isInternationalShipment` | boolean | `is_international_shipment` | – | Whether the parcel comes from or goes abroad |
| `userAddressIsVerified` | boolean | no | – | About your account, not the parcel |
| `valueAddedServices` | list | no | – | Only seen empty |
| `badges` | list | no | – | Only seen empty |
| `mailpieceBadges` | list | no | – | Only seen empty |
| `billingItems` | list | no | – | Only seen empty |
| `orderedServices` | list | no | – | Only seen empty |
| `mailpieceOrderedServices` | list | no | – | Only seen empty |
| `availableServices` | list | no | – | Only seen empty |
| `sendingOrder` | not confirmed | no | – | No filled value seen yet |

### `mailpieceStatus`

An object: the current status.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `mailpieceStatus.status` | string, such as `DELIVERED` or `RETURNED` | no | `status`, `raw_status`, `delivered`, `pickup` | Already in `status` |
| `mailpieceStatus.title` | string | no | – | The carrier's wording of the status |
| `mailpieceStatus.subtitle` | string | no | – | Free text, such as a date or a place |
| `mailpieceStatus.timestamp` | integer, milliseconds | no | `delivered_at` | Already in `delivered_at` |
| `mailpieceStatus.endTimestamp` | not confirmed | no | – | No filled value seen yet |
| `mailpieceStatus.isComplete` | boolean | no | – | Also true for a returned parcel |
| `mailpieceStatus.reason` | string | `status_reason` | – | The carrier's reason for a problem or return, such as recipient not found |

### `deliveryAddress`

An object: where the parcel goes.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `deliveryAddress.locationPrecision` | string | no | – | Only steers the carrier's own map |
| `deliveryAddress.address` | string | no | – | Personal |
| `deliveryAddress.addressType` | string, such as `OTHER` | no | – | The meaning of the values is not known |
| `deliveryAddress.postboxDeliveryStatus` | string, such as `NOT_POSSIBLE` | `postbox_delivery_status` | – | Whether it can go in your postbox |
| `deliveryAddress.pickupOffice` | not confirmed | no | `pickup_point`, `pickup` | Already in `pickup_point` |
| `deliveryAddress.timeRange` | not confirmed | no | `planned_from`, `planned_to` | Already in `planned_from` |
| `deliveryAddress.collectionCode` | not confirmed | no | – | Opens something or gives access |

### `deliveryAddress.location`

An object: a point on the map.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `deliveryAddress.location.latitude` | number | no | – | A live or personal position |
| `deliveryAddress.location.longitude` | number | no | – | A live or personal position |

### `deliveryAddress.addressDetail`

An object: the address.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `deliveryAddress.addressDetail.city` | string | no | `receiver` | Already in `receiver` |
| `deliveryAddress.addressDetail.zip4` | string | no | `receiver` | Already in `receiver` |

### `physicalDimensions`

An object: size and weight.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `physicalDimensions.dimensions` | string, such as `40.0 x 25.0 x 15.5 cm` | no | `dimensions` | Already in `dimensions` |
| `physicalDimensions.weight` | string, such as `1.14 kg` | no | `weight` | Already in `weight` |

### `orders`

An object: services ordered for the parcel.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `orders.orderedServices` | list | no | – | Only seen empty |

### `events`

A list of objects: every status so far. `events.title` means `title` on every
entry. Turn on the parcel history option to get these as the `history`
attribute.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `events.timestamp` | integer, milliseconds | no | `history` | Already in `history` |
| `events.title` | string | no | `history` | Already in `history` |
| `events.subtitle` | string | no | `history` | May hold the place of a scan |
| `events.eventType` | string, such as `OTHER` | no | – | Every event has the same value |
| `events.locationPrecision` | string | no | – | Only steers the carrier's own map |

### `events.location`

An object: a point on the map.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `events.location.latitude` | number | no | – | A live or personal position |
| `events.location.longitude` | number | no | – | A live or personal position |

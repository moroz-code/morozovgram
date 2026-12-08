# Telegram StarGift transport codec

`MorozGiftCodec` serializes and deserializes the actual `TL_stars.StarGift`
object using Telegram's TL schema. It preserves the full object, including
standard/collectible gift fields and embedded attributes, instead of reducing a
gift to a display slug or a locally drawn card.

The codec is only the serialization layer. It does not by itself send a gift,
create a chat message, bypass Telegram Stars payments, or deliver anything to
another device. Those operations require the separate paired-device relay and
message reconstruction integration.

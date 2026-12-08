package org.telegram.messenger;

import android.util.Base64;

import org.telegram.tgnet.NativeByteBuffer;
import org.telegram.tgnet.TLRPC;
import org.telegram.tgnet.tl.TL_stars;

/**
 * Lossless transport codec for Telegram's own StarGift TL objects.
 * This deliberately serializes the complete Telegram object (including attributes,
 * sticker documents and collectible metadata), rather than inventing a visual slug.
 */
public final class MorozGiftCodec {
    private MorozGiftCodec() {}

    public static String encodeAction(TLRPC.MessageAction action) {
        if (!(action instanceof TLRPC.TL_messageActionStarGift)
                && !(action instanceof TLRPC.TL_messageActionStarGiftUnique)) {
            throw new IllegalArgumentException("Only native Telegram StarGift actions are supported");
        }
        NativeByteBuffer buffer = null;
        try {
            buffer = new NativeByteBuffer(action.getObjectSize());
            action.serializeToStream(buffer);
            int length = buffer.position();
            byte[] bytes = new byte[length];
            buffer.position(0);
            buffer.readBytes(bytes, true);
            return Base64.encodeToString(bytes, Base64.NO_WRAP);
        } catch (Exception e) {
            throw new IllegalStateException("Unable to serialize Telegram gift action", e);
        } finally {
            if (buffer != null) {
                buffer.reuse();
            }
        }
    }

    public static TLRPC.MessageAction decodeAction(String encoded) {
        if (encoded == null || encoded.isEmpty()) {
            throw new IllegalArgumentException("encoded action is empty");
        }
        byte[] bytes = Base64.decode(encoded, Base64.NO_WRAP);
        if (bytes.length < 4 || bytes.length > 350 * 1024) {
            throw new IllegalArgumentException("Invalid gift action payload size");
        }
        NativeByteBuffer buffer = null;
        try {
            buffer = new NativeByteBuffer(bytes.length);
            buffer.writeBytes(bytes);
            buffer.position(0);
            int constructor = buffer.readInt32(true);
            TLRPC.MessageAction action = TLRPC.MessageAction.TLdeserialize(buffer, constructor, true);
            if (!(action instanceof TLRPC.TL_messageActionStarGift)
                    && !(action instanceof TLRPC.TL_messageActionStarGiftUnique)) {
                throw new IllegalArgumentException("Payload is not a Telegram StarGift action");
            }
            if (buffer.remaining() != 0) {
                throw new IllegalArgumentException("Trailing data in gift action payload");
            }
            return action;
        } catch (Exception e) {
            if (e instanceof IllegalArgumentException) {
                throw (IllegalArgumentException) e;
            }
            throw new IllegalArgumentException("Unable to deserialize Telegram gift action", e);
        } finally {
            if (buffer != null) {
                buffer.reuse();
            }
        }
    }

    public static String encode(TL_stars.StarGift gift) {
        if (gift == null) {
            throw new IllegalArgumentException("gift == null");
        }
        NativeByteBuffer buffer = null;
        try {
            buffer = new NativeByteBuffer(gift.getObjectSize());
            gift.serializeToStream(buffer);
            int length = buffer.position();
            byte[] bytes = new byte[length];
            buffer.position(0);
            buffer.readBytes(bytes, true);
            return Base64.encodeToString(bytes, Base64.NO_WRAP);
        } catch (Exception e) {
            throw new IllegalStateException("Unable to serialize Telegram StarGift", e);
        } finally {
            if (buffer != null) {
                buffer.reuse();
            }
        }
    }

    public static TL_stars.StarGift decode(String encoded) {
        if (encoded == null || encoded.isEmpty()) {
            throw new IllegalArgumentException("encoded gift is empty");
        }
        byte[] bytes;
        try {
            bytes = Base64.decode(encoded, Base64.NO_WRAP);
        } catch (IllegalArgumentException e) {
            throw new IllegalArgumentException("Invalid gift payload encoding", e);
        }
        if (bytes.length < 4 || bytes.length > 350 * 1024) {
            throw new IllegalArgumentException("Invalid gift payload size");
        }

        NativeByteBuffer buffer = null;
        try {
            buffer = new NativeByteBuffer(bytes.length);
            buffer.writeBytes(bytes);
            buffer.position(0);
            int constructor = buffer.readInt32(true);
            TL_stars.StarGift gift = TL_stars.StarGift.TLdeserialize(buffer, constructor, true);
            if (gift == null || buffer.remaining() != 0) {
                throw new IllegalArgumentException("Invalid or trailing StarGift data");
            }
            return gift;
        } catch (Exception e) {
            if (e instanceof IllegalArgumentException) {
                throw (IllegalArgumentException) e;
            }
            throw new IllegalArgumentException("Unable to deserialize Telegram StarGift", e);
        } finally {
            if (buffer != null) {
                buffer.reuse();
            }
        }
    }
}

/* Server-synced Morozovgram gift cards rendered from ordinary chat messages. */
package org.telegram.messenger;

import android.graphics.Canvas;
import android.graphics.Path;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.os.SystemClock;

import org.telegram.ui.Components.RLottieDrawable;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.TextUtils;
import android.text.style.ReplacementSpan;

import org.telegram.tgnet.TLRPC;

import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class MorozGiftRenderer {
    private static final Pattern COMMAND = Pattern.compile(
            "^\\s*/?gift\\s+([A-Za-z0-9][A-Za-z0-9_.-]{0,79})(?:\\s+([\\s\\S]*))?\\s*$",
            Pattern.CASE_INSENSITIVE);

    private MorozGiftRenderer() {}

    private static String regularGiftId(String slug) {
        switch (slug.toLowerCase(Locale.US)) {
            case "bear":
            case "teddy":
            case "teddybear":
                return "5170233102089322756";
            case "heart":
            case "hearts":
            case "love":
                return "5170145012310081615";
            case "rose":
            case "flower":
            case "flowers":
                return "5168103777563050263";
            case "present":
            case "gift":
            case "giftbox":
                return "5170250947678437525";
            case "cake":
                return "5170144170496491616";
            case "bouquet":
                return "5170314324215857265";
            case "rocket":
                return "5170564780938756245";
            case "cup":
            case "trophy":
                return "5168043875654172773";
            case "ring":
            case "diamondring":
                return "5170690322832818290";
            case "diamond":
                return "5170521118301225164";
            case "champagne":
            case "bottle":
                return "6028601630662853006";
            default:
                return null;
        }
    }

    public static CharSequence decorate(MessageObject message, CharSequence currentText) {
        if (message == null || currentText == null || message.messageOwner == null) return currentText;
        if (message.getDialogId() <= 0
                || !(message.messageOwner.peer_id instanceof TLRPC.TL_peerUser)) return currentText;

        TLRPC.Message raw = message.messageOwner;
        if (!(raw instanceof TLRPC.TL_message || raw instanceof TLRPC.TL_messageForwarded_old2)
                || raw.media != null && !(raw.media instanceof TLRPC.TL_messageMediaEmpty)
                || raw.message == null) return currentText;
        if (currentText instanceof Spanned) {
            GiftCardSpan[] spans = ((Spanned) currentText).getSpans(0, currentText.length(), GiftCardSpan.class);
            if (spans != null && spans.length > 0) return currentText;
        }

        Matcher matcher = COMMAND.matcher(raw.message);
        if (!matcher.matches()) return currentText;

        String slug = matcher.group(1);
        String caption = matcher.group(2);
        int captionStart = matcher.start(2);
        SpannableStringBuilder result = new SpannableStringBuilder("\uFFFC");
        result.setSpan(new GiftCardSpan(slug), 0, 1, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        if (!TextUtils.isEmpty(caption) && captionStart >= 0 && captionStart <= currentText.length()) {
            result.append("\n");
            result.append(currentText.subSequence(captionStart, currentText.length()));
        }
        return result;
    }

    public static boolean needsAnimation(CharSequence value) {
        if (!(value instanceof Spanned)) return false;
        GiftCardSpan[] spans = ((Spanned) value).getSpans(0, value.length(), GiftCardSpan.class);
        if (spans == null) return false;
        for (GiftCardSpan span : spans) {
            if (span != null && (span.downloadStarted && !span.downloadFinished
                    || span.giftAnimation != null && span.giftAnimation.isRunning()
                    || span.animationStartedAt != 0L && SystemClock.uptimeMillis() - span.animationStartedAt < 2600L)) return true;
        }
        return false;
    }

    private static final class GiftCardSpan extends ReplacementSpan {
        private static final int WIDTH_DP = 224;
        private static final int HEIGHT_DP = 224;
        private final String slug;
        private final String title;
        private final String emoji;
        private final int startColor;
        private final int endColor;
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint border = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.SUBPIXEL_TEXT_FLAG);
        private final Paint icon = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.SUBPIXEL_TEXT_FLAG);
        private final RectF rect = new RectF();
        private long animationStartedAt;
        private volatile boolean downloadStarted;
        private volatile boolean downloadFinished;
        private volatile RLottieDrawable giftAnimation;
        private volatile boolean fullCardAnimation = true;
        private final Path clipPath = new Path();

        private void loadGiftAnimation() {
            if (downloadStarted) return;
            downloadStarted = true;
            Thread loader = new Thread(() -> {
                File cacheDir = new File(ApplicationLoader.getFilesDirFixed(), "moroz_gifts");
                String giftId = regularGiftId(slug);
                fullCardAnimation = giftId == null;
                String assetName = giftId == null ? slug.toLowerCase(Locale.US) + ".tgs" : "gift_" + giftId + ".tgs";
                String assetUrl = giftId == null
                        ? "https://nft.fragment.com/gift/" + assetName
                        : "https://denzyve.github.io/cdn-telegram-gifts/assets/tgs/" + assetName;
                File cacheFile = new File(cacheDir, assetName);
                HttpURLConnection connection = null;
                try {
                    if (!cacheDir.exists() && !cacheDir.mkdirs()) {
                        throw new IllegalStateException("Cannot create gift cache");
                    }
                    if (!cacheFile.isFile() || cacheFile.length() == 0) {
                        URL url = new URL(assetUrl);
                        connection = (HttpURLConnection) url.openConnection();
                        connection.setConnectTimeout(8000);
                        connection.setReadTimeout(12000);
                        connection.setInstanceFollowRedirects(true);
                        connection.setRequestProperty("User-Agent", "Morozovgram/1.0");
                        connection.connect();
                        if (connection.getResponseCode() != HttpURLConnection.HTTP_OK) {
                            throw new IllegalStateException("Gift animation HTTP " + connection.getResponseCode());
                        }
                        File temp = new File(cacheDir, cacheFile.getName() + ".tmp");
                        try (InputStream input = connection.getInputStream();
                             FileOutputStream output = new FileOutputStream(temp)) {
                            byte[] buffer = new byte[8192];
                            int total = 0;
                            int count;
                            while ((count = input.read(buffer)) != -1) {
                                total += count;
                                if (total > 5 * 1024 * 1024) {
                                    throw new IllegalStateException("Gift animation is too large");
                                }
                                output.write(buffer, 0, count);
                            }
                        }
                        if (!temp.renameTo(cacheFile)) {
                            temp.delete();
                            throw new IllegalStateException("Cannot store gift animation");
                        }
                    }
                    if (!cacheFile.isFile() || cacheFile.length() == 0) {
                        throw new IllegalStateException("Empty gift animation");
                    }
                    AndroidUtilities.runOnUIThread(() -> {
                        try {
                            RLottieDrawable animation = new RLottieDrawable(
                                    cacheFile, null, AndroidUtilities.dp(WIDTH_DP),
                                    AndroidUtilities.dp(HEIGHT_DP), null, false, null, 0, false);
                            animation.setAutoRepeat(1);
                            animation.start();
                            giftAnimation = animation;
                        } catch (Throwable ignored) {
                            giftAnimation = null;
                        }
                        downloadFinished = true;
                    });
                } catch (Throwable ignored) {
                    downloadFinished = true;
                    cacheFile.delete();
                } finally {
                    if (connection != null) connection.disconnect();
                }
            }, "MorozovgramGiftAnimation");
            loader.setDaemon(true);
            loader.start();
        }

        GiftCardSpan(String slug) {
            this.slug = slug;
            String value = slug.toLowerCase(Locale.US);
            if (value.contains("bear") || value.contains("teddy") || value.contains("pepe") || value.contains("plush")) {
                title = "TEDDY BEAR"; emoji = "\uD83E\uDDF8";
                startColor = Color.rgb(112, 67, 55); endColor = Color.rgb(205, 133, 87);
            } else if (value.contains("ring")) {
                title = "DIAMOND RING"; emoji = "\uD83D\uDC8D";
                startColor = Color.rgb(47, 64, 107); endColor = Color.rgb(117, 102, 177);
            } else if (value.contains("heart") || value.contains("love")) {
                title = "LOVE HEART"; emoji = "\uD83D\uDC96";
                startColor = Color.rgb(119, 39, 78); endColor = Color.rgb(222, 91, 132);
            } else if (value.contains("rose") || value.contains("flower")) {
                title = "ROSE BOUQUET"; emoji = "\uD83C\uDF39";
                startColor = Color.rgb(97, 39, 72); endColor = Color.rgb(193, 81, 111);
            } else if (value.contains("crown")) {
                title = "ROYAL CROWN"; emoji = "\uD83D\uDC51";
                startColor = Color.rgb(99, 69, 24); endColor = Color.rgb(202, 153, 55);
            } else if (value.contains("diamond")) {
                title = "DIAMOND"; emoji = "\uD83D\uDC8E";
                startColor = Color.rgb(30, 82, 105); endColor = Color.rgb(88, 166, 190);
            } else {
                title = "COLLECTIBLE GIFT"; emoji = "\uD83C\uDF81";
                startColor = Color.rgb(72, 54, 105); endColor = Color.rgb(147, 91, 160);
            }
            border.setStyle(Paint.Style.STROKE);
            border.setStrokeWidth(AndroidUtilities.dp(1));
            border.setColor(0x66FFFFFF);
            text.setColor(0xEFFFFFFF);
            text.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
            icon.setColor(Color.WHITE);
            icon.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
        }

        @Override
        public int getSize(Paint paint, CharSequence source, int start, int end, Paint.FontMetricsInt fm) {
            int height = AndroidUtilities.dp(HEIGHT_DP);
            if (fm != null) {
                fm.ascent = -height; fm.descent = 0; fm.top = -height; fm.bottom = 0;
            }
            return AndroidUtilities.dp(WIDTH_DP);
        }

        @Override
        public void draw(Canvas canvas, CharSequence source, int start, int end,
                         float x, int top, int y, int bottom, Paint sourcePaint) {
            float width = AndroidUtilities.dp(WIDTH_DP);
            float height = AndroidUtilities.dp(HEIGHT_DP);
            float radius = AndroidUtilities.dp(18);
            float cardTop = y - height;
            loadGiftAnimation();
            rect.set(x, cardTop, x + width, cardTop + height);
            int save = canvas.save();
            canvas.clipRect(rect);
            fill.setShader(new LinearGradient(x, cardTop, x + width, cardTop + height,
                    startColor, endColor, Shader.TileMode.CLAMP));
            canvas.drawRoundRect(rect, radius, radius, fill);
            fill.setShader(null);
            rect.inset(AndroidUtilities.dp(5), AndroidUtilities.dp(5));
            fill.setColor(0x12FFFFFF);
            canvas.drawRoundRect(rect, AndroidUtilities.dp(14), AndroidUtilities.dp(14), fill);
            rect.inset(-AndroidUtilities.dp(5), -AndroidUtilities.dp(5));
            canvas.drawRoundRect(rect, radius, radius, border);

            RLottieDrawable animation = giftAnimation;
            if (animation != null && fullCardAnimation) {
                int animationSave = canvas.save();
                clipPath.reset();
                clipPath.addRoundRect(rect, radius, radius, Path.Direction.CW);
                canvas.clipPath(clipPath);
                animation.setBounds((int) x, (int) cardTop, (int) (x + width), (int) (cardTop + height));
                animation.draw(canvas);
                canvas.restoreToCount(animationSave);
                text.setTextSize(AndroidUtilities.dp(9)); text.setAlpha(220);
                canvas.drawText("MOROZOVGRAM  /  GIFT", x + AndroidUtilities.dp(15), cardTop + AndroidUtilities.dp(22), text);
                text.setTextSize(AndroidUtilities.dp(9)); text.setAlpha(255);
                String button = "ПОСМОТРЕТЬ";
                float buttonWidth = text.measureText(button);
                float buttonTop = cardTop + height - AndroidUtilities.dp(24);
                fill.setColor(0x66000000);
                rect.set(x + AndroidUtilities.dp(62), buttonTop - AndroidUtilities.dp(15),
                        x + width - AndroidUtilities.dp(62), buttonTop + AndroidUtilities.dp(2));
                canvas.drawRoundRect(rect, AndroidUtilities.dp(9), AndroidUtilities.dp(9), fill);
                canvas.drawText(button, x + (width - buttonWidth) / 2f, buttonTop - AndroidUtilities.dp(3), text);
                canvas.restoreToCount(save);
                return;
            }

            fill.setColor(0x26FFFFFF);
            canvas.drawCircle(x + width * .82f, cardTop + height * .23f, AndroidUtilities.dp(26), fill);
            canvas.drawCircle(x + width * .15f, cardTop + height * .76f, AndroidUtilities.dp(19), fill);
            fill.setColor(0xBFFFFFFF);
            canvas.drawCircle(x + width * .14f, cardTop + height * .25f, AndroidUtilities.dp(1.6f), fill);
            canvas.drawCircle(x + width * .84f, cardTop + height * .68f, AndroidUtilities.dp(1.4f), fill);
            text.setTextSize(AndroidUtilities.dp(9)); text.setAlpha(220);
            canvas.drawText("MOROZOVGRAM  /  GIFT", x + AndroidUtilities.dp(15), cardTop + AndroidUtilities.dp(22), text);
            icon.setTextSize(AndroidUtilities.dp(65));
            float iconWidth = icon.measureText(emoji);
            Paint.FontMetrics metrics = icon.getFontMetrics();
            float baseline = cardTop + AndroidUtilities.dp(98) - (metrics.ascent + metrics.descent) / 2f;
            if (animationStartedAt == 0L) animationStartedAt = SystemClock.uptimeMillis();
            float elapsed = SystemClock.uptimeMillis() - animationStartedAt;
            int iconSave = canvas.save();
            if (elapsed < 2600L) {
                float pulse = 1.0f + 0.06f * (float) Math.sin(elapsed / 140.0f);
                canvas.scale(pulse, pulse, x + width / 2f, cardTop + AndroidUtilities.dp(98));
            }
            if (animation != null) {
                int stickerSize = AndroidUtilities.dp(112);
                animation.setBounds(
                        (int) (x + (width - stickerSize) / 2f),
                        (int) (cardTop + AndroidUtilities.dp(38)),
                        (int) (x + (width + stickerSize) / 2f),
                        (int) (cardTop + AndroidUtilities.dp(38) + stickerSize));
                animation.draw(canvas);
            } else {
                canvas.drawText(emoji, x + (width - iconWidth) / 2f, baseline, icon);
            }
            canvas.restoreToCount(iconSave);
            text.setTextSize(AndroidUtilities.dp(13)); text.setAlpha(255);
            float titleWidth = text.measureText(title);
            canvas.drawText(title, x + (width - titleWidth) / 2f, cardTop + AndroidUtilities.dp(132), text);
            text.setTextSize(AndroidUtilities.dp(8)); text.setAlpha(190);
            String serial = slug.length() > 25 ? slug.substring(0, 25) : slug;
            float serialWidth = text.measureText(serial);
            canvas.drawText(serial, x + (width - serialWidth) / 2f, cardTop + AndroidUtilities.dp(148), text);

            float buttonLeft = x + AndroidUtilities.dp(62);
            float buttonTop = cardTop + AndroidUtilities.dp(154);
            rect.set(buttonLeft, buttonTop, x + width - AndroidUtilities.dp(62),
                    buttonTop + AndroidUtilities.dp(22));
            fill.setColor(0x36FFFFFF);
            canvas.drawRoundRect(rect, AndroidUtilities.dp(11), AndroidUtilities.dp(11), fill);
            text.setTextSize(AndroidUtilities.dp(9)); text.setAlpha(255);
            String button = "ПОСМОТРЕТЬ";
            float buttonWidth = text.measureText(button);
            canvas.drawText(button, x + (width - buttonWidth) / 2f,
                    buttonTop + AndroidUtilities.dp(14.5f), text);

            canvas.restoreToCount(save);
        }
    }
}
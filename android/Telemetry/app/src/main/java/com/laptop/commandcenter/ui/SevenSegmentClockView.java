package com.laptop.commandcenter.ui;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.util.AttributeSet;
import android.view.View;

import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Locale;

/**
 * Classic seven-segment LED digital clock with date readout on pure black background.
 */
public class SevenSegmentClockView extends View {

    // Bitmask order: a(0), b(1), c(2), d(3), e(4), f(5), g(6)
    private static final int[] DIGIT_MASKS = new int[] {
            0b0111111, // 0
            0b0000110, // 1
            0b1011011, // 2
            0b1001111, // 3
            0b1100110, // 4
            0b1101101, // 5
            0b1111101, // 6
            0b0000111, // 7
            0b1111111, // 8
            0b1101111  // 9
    };

    private final Paint litPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint glowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint ghostPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint textPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint datePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path segPath = new Path();

    private int accentColor = Color.parseColor("#00FF66");
    private boolean use24Hour = false;

    private final SimpleDateFormat dateFmt = new SimpleDateFormat("EEE · MMM dd, yyyy", Locale.US);

    public SevenSegmentClockView(Context context) {
        super(context);
        init();
    }

    public SevenSegmentClockView(Context context, AttributeSet attrs) {
        super(context, attrs);
        init();
    }

    public SevenSegmentClockView(Context context, AttributeSet attrs, int defStyleAttr) {
        super(context, attrs, defStyleAttr);
        init();
    }

    private void init() {
        litPaint.setStyle(Paint.Style.FILL);
        glowPaint.setStyle(Paint.Style.STROKE);
        ghostPaint.setStyle(Paint.Style.FILL);
        textPaint.setTypeface(Typeface.create(Typeface.MONOSPACE, Typeface.BOLD));
        datePaint.setTypeface(Typeface.create(Typeface.MONOSPACE, Typeface.BOLD));
        datePaint.setTextAlign(Paint.Align.CENTER);
        applyColor(accentColor);
    }

    public void configure(int color, boolean is24Hour) {
        this.use24Hour = is24Hour;
        applyColor(color);
        invalidate();
    }

    private void applyColor(int color) {
        this.accentColor = color;
        int r = Color.red(color);
        int g = Color.green(color);
        int b = Color.blue(color);
        litPaint.setColor(color);
        glowPaint.setColor(Color.argb(55, r, g, b));
        ghostPaint.setColor(Color.argb(24, r, g, b));
        textPaint.setColor(color);
        datePaint.setColor(Color.argb(220, r, g, b));
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        canvas.drawColor(Color.BLACK);

        int w = getWidth();
        int h = getHeight();
        if (w <= 0 || h <= 0) {
            return;
        }

        Calendar cal = Calendar.getInstance();
        int hour24 = cal.get(Calendar.HOUR_OF_DAY);
        int minute = cal.get(Calendar.MINUTE);
        int second = cal.get(Calendar.SECOND);
        boolean isPm = hour24 >= 12;
        int displayHour = use24Hour ? hour24 : (hour24 % 12 == 0 ? 12 : hour24 % 12);

        // Layout metrics sized for both portrait and landscape
        float maxClockW = w * 0.86f;
        float maxClockH = h * 0.56f;
        // Total horizontal ratio: 4 main digits (4 * 1.0) + colon (0.45) + gaps + seconds (1.25)
        float digitW = Math.min(maxClockW / 6.3f, maxClockH * 0.54f);
        float digitH = digitW * 1.82f;
        float secW = digitW * 0.48f;
        float secH = secW * 1.82f;
        float gap = digitW * 0.18f;
        float colonW = digitW * 0.36f;

        float totalW = (digitW * 4f) + (gap * 3f) + colonW + (secW * 2f) + (gap * 2.2f);
        float startX = (w - totalW) / 2f;
        float startY = (h * 0.44f) - (digitH / 2f);

        glowPaint.setStrokeWidth(Math.max(2f, digitW * 0.08f));

        int hTens = displayHour / 10;
        int hOnes = displayHour % 10;
        int mTens = minute / 10;
        int mOnes = minute % 10;
        int sTens = second / 10;
        int sOnes = second % 10;

        float x = startX;
        // Suppress leading zero in 12h mode (render ghost segments only)
        drawDigit(canvas, (use24Hour || hTens > 0) ? hTens : -1, x, startY, digitW, digitH);
        x += digitW + gap;
        drawDigit(canvas, hOnes, x, startY, digitW, digitH);
        x += digitW + gap * 0.6f;

        // Blinking colon
        boolean colonOn = (second % 2 == 0);
        float dotR = Math.max(3f, digitW * 0.09f);
        float cx = x + colonW * 0.5f;
        Paint colonPaint = colonOn ? litPaint : ghostPaint;
        canvas.drawCircle(cx, startY + digitH * 0.32f, dotR, colonPaint);
        canvas.drawCircle(cx, startY + digitH * 0.68f, dotR, colonPaint);
        x += colonW + gap * 0.6f;

        drawDigit(canvas, mTens, x, startY, digitW, digitH);
        x += digitW + gap;
        drawDigit(canvas, mOnes, x, startY, digitW, digitH);
        x += digitW + gap * 1.4f;

        // Seconds aligned to bottom of main digits
        float secY = startY + digitH - secH;
        drawDigit(canvas, sTens, x, secY, secW, secH);
        x += secW + gap * 0.6f;
        drawDigit(canvas, sOnes, x, secY, secW, secH);

        // AM / PM badge above seconds in 12h mode
        if (!use24Hour) {
            textPaint.setTextSize(Math.max(12f, secH * 0.30f));
            canvas.drawText(isPm ? "PM" : "AM", x - secW * 0.65f, startY + secH * 0.38f, textPaint);
        }

        // Date readout underneath
        String dateText = dateFmt.format(cal.getTime()).toUpperCase(Locale.US);
        datePaint.setTextSize(Math.max(14f, digitH * 0.16f));
        canvas.drawText(dateText, w / 2f, startY + digitH + datePaint.getTextSize() * 1.9f, datePaint);
    }

    private void drawDigit(Canvas canvas, int digit, float x, float y, float w, float h) {
        int mask = (digit >= 0 && digit <= 9) ? DIGIT_MASKS[digit] : 0;
        float t = Math.max(3f, w * 0.16f);
        float halfH = h / 2f;
        float inset = t * 0.15f;

        for (int seg = 0; seg < 7; seg++) {
            buildSegmentPath(seg, x, y, w, h, halfH, t, inset);
            boolean lit = (mask & (1 << seg)) != 0;
            if (lit) {
                canvas.drawPath(segPath, glowPaint);
                canvas.drawPath(segPath, litPaint);
            } else {
                canvas.drawPath(segPath, ghostPaint);
            }
        }
    }

    private void buildSegmentPath(
            int seg, float x, float y, float w, float h, float halfH, float t, float inset) {
        segPath.reset();
        float ht = t / 2f;
        switch (seg) {
            case 0: // a - top horizontal
                horizSeg(x + ht + inset, y, x + w - ht - inset, y, ht);
                break;
            case 1: // b - top-right vertical
                vertSeg(x + w - ht, y + ht + inset, x + w - ht, y + halfH - ht * 0.5f - inset, ht);
                break;
            case 2: // c - bottom-right vertical
                vertSeg(x + w - ht, y + halfH + ht * 0.5f + inset, x + w - ht, y + h - ht - inset, ht);
                break;
            case 3: // d - bottom horizontal
                horizSeg(x + ht + inset, y + h - t, x + w - ht - inset, y + h - t, ht);
                break;
            case 4: // e - bottom-left vertical
                vertSeg(x + ht, y + halfH + ht * 0.5f + inset, x + ht, y + h - ht - inset, ht);
                break;
            case 5: // f - top-left vertical
                vertSeg(x + ht, y + ht + inset, x + ht, y + halfH - ht * 0.5f - inset, ht);
                break;
            case 6: // g - middle horizontal
                horizSeg(x + ht + inset, y + halfH - ht, x + w - ht - inset, y + halfH - ht, ht);
                break;
            default:
                break;
        }
    }

    private void horizSeg(float x1, float yTop, float x2, float unused, float ht) {
        float ym = yTop + ht;
        segPath.moveTo(x1, ym);
        segPath.lineTo(x1 + ht, yTop);
        segPath.lineTo(x2 - ht, yTop);
        segPath.lineTo(x2, ym);
        segPath.lineTo(x2 - ht, yTop + 2f * ht);
        segPath.lineTo(x1 + ht, yTop + 2f * ht);
        segPath.close();
    }

    private void vertSeg(float xc, float y1, float unused, float y2, float ht) {
        segPath.moveTo(xc, y1);
        segPath.lineTo(xc + ht, y1 + ht);
        segPath.lineTo(xc + ht, y2 - ht);
        segPath.lineTo(xc, y2);
        segPath.lineTo(xc - ht, y2 - ht);
        segPath.lineTo(xc - ht, y1 + ht);
        segPath.close();
    }
}

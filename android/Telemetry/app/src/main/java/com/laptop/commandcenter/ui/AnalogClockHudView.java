package com.laptop.commandcenter.ui;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.util.AttributeSet;
import android.view.View;

import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Locale;

/**
 * Minimal analog standby clock on pure black background with customizable accent color and date.
 */
public class AnalogClockHudView extends View {

    private final Paint ringPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint tickPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint hourPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint minPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint secPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint centerPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint datePaint = new Paint(Paint.ANTI_ALIAS_FLAG);

    private int accentColor = Color.parseColor("#00FF66");
    private final SimpleDateFormat dateFmt = new SimpleDateFormat("EEE · MMM dd, yyyy", Locale.US);

    public AnalogClockHudView(Context context) {
        super(context);
        init();
    }

    public AnalogClockHudView(Context context, AttributeSet attrs) {
        super(context, attrs);
        init();
    }

    public AnalogClockHudView(Context context, AttributeSet attrs, int defStyleAttr) {
        super(context, attrs, defStyleAttr);
        init();
    }

    private void init() {
        ringPaint.setStyle(Paint.Style.STROKE);
        tickPaint.setStyle(Paint.Style.STROKE);
        tickPaint.setStrokeCap(Paint.Cap.ROUND);

        hourPaint.setStyle(Paint.Style.STROKE);
        hourPaint.setStrokeCap(Paint.Cap.ROUND);

        minPaint.setStyle(Paint.Style.STROKE);
        minPaint.setStrokeCap(Paint.Cap.ROUND);

        secPaint.setStyle(Paint.Style.STROKE);
        secPaint.setStrokeCap(Paint.Cap.ROUND);

        centerPaint.setStyle(Paint.Style.FILL);

        datePaint.setTextAlign(Paint.Align.CENTER);
        datePaint.setTypeface(Typeface.create(Typeface.MONOSPACE, Typeface.BOLD));
        setAccentColor(accentColor);
    }

    public void setAccentColor(int color) {
        this.accentColor = color;
        int r = Color.red(color);
        int g = Color.green(color);
        int b = Color.blue(color);
        ringPaint.setColor(Color.argb(90, r, g, b));
        hourPaint.setColor(color);
        minPaint.setColor(color);
        secPaint.setColor(Color.argb(230, r, g, b));
        centerPaint.setColor(color);
        datePaint.setColor(Color.argb(210, r, g, b));
        invalidate();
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

        float cx = w / 2f;
        float cy = h * 0.44f;
        float radius = Math.min(w * 0.42f, h * 0.36f);
        if (radius <= 16f) {
            return;
        }

        ringPaint.setStrokeWidth(Math.max(2f, radius * 0.025f));
        canvas.drawCircle(cx, cy, radius, ringPaint);

        int r = Color.red(accentColor);
        int g = Color.green(accentColor);
        int b = Color.blue(accentColor);

        for (int i = 0; i < 60; i++) {
            double ang = Math.toRadians(i * 6.0 - 90.0);
            float cos = (float) Math.cos(ang);
            float sin = (float) Math.sin(ang);
            boolean isHour = (i % 5 == 0);
            float inner = isHour ? radius * 0.84f : radius * 0.91f;
            float outer = radius * 0.96f;
            tickPaint.setStrokeWidth(isHour ? Math.max(2.5f, radius * 0.028f) : Math.max(1f, radius * 0.012f));
            tickPaint.setColor(isHour ? Color.argb(230, r, g, b) : Color.argb(75, r, g, b));
            canvas.drawLine(cx + inner * cos, cy + inner * sin, cx + outer * cos, cy + outer * sin, tickPaint);
        }

        Calendar cal = Calendar.getInstance();
        float sec = cal.get(Calendar.SECOND);
        float min = cal.get(Calendar.MINUTE) + sec / 60f;
        float hr = (cal.get(Calendar.HOUR) % 12) + min / 60f;

        drawHand(canvas, cx, cy, hr * 30f, radius * 0.52f, Math.max(4f, radius * 0.055f), hourPaint);
        drawHand(canvas, cx, cy, min * 6f, radius * 0.74f, Math.max(3f, radius * 0.036f), minPaint);
        drawHand(canvas, cx, cy, sec * 6f, radius * 0.82f, Math.max(1.5f, radius * 0.016f), secPaint);

        canvas.drawCircle(cx, cy, Math.max(4f, radius * 0.05f), centerPaint);

        String dateText = dateFmt.format(cal.getTime()).toUpperCase(Locale.US);
        datePaint.setTextSize(Math.max(13f, radius * 0.14f));
        canvas.drawText(dateText, cx, cy + radius + datePaint.getTextSize() * 2.0f, datePaint);
    }

    private static void drawHand(
            Canvas canvas, float cx, float cy, float deg, float length, float width, Paint paint) {
        double rad = Math.toRadians(deg - 90.0);
        paint.setStrokeWidth(width);
        canvas.drawLine(cx, cy, cx + length * (float) Math.cos(rad), cy + length * (float) Math.sin(rad), paint);
    }
}

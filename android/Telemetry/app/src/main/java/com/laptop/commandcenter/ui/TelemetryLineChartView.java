package com.laptop.commandcenter.ui;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Shader;
import android.util.AttributeSet;
import android.view.View;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Lightweight native Canvas line chart optimized for Android 6.0.1 (API 23) and 3 GB RAM.
 */
public class TelemetryLineChartView extends View {

    private final Paint gridPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint linePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint secondaryPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint labelPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

    private final Path linePath = new Path();
    private final Path fillPath = new Path();
    private final Path secondaryPath = new Path();

    private final List<Float> primaryValues = new ArrayList<>(64);
    private final List<Float> secondaryValues = new ArrayList<>(64);

    private int lineColor = Color.parseColor("#00E5FF");
    private int secondaryColor = Color.parseColor("#2979FF");
    private float minY = 0f;
    private float maxY = 100f;
    private boolean autoScale = false;
    private String unit = "%";
    private int lastGradientHeight = -1;

    public TelemetryLineChartView(Context context) {
        super(context);
        init();
    }

    public TelemetryLineChartView(Context context, AttributeSet attrs) {
        super(context, attrs);
        init();
    }

    public TelemetryLineChartView(Context context, AttributeSet attrs, int defStyleAttr) {
        super(context, attrs, defStyleAttr);
        init();
    }

    private void init() {
        float density = getResources().getDisplayMetrics().density;

        gridPaint.setColor(Color.parseColor("#1E293B"));
        gridPaint.setStrokeWidth(1f * density);
        gridPaint.setStyle(Paint.Style.STROKE);

        linePaint.setColor(lineColor);
        linePaint.setStrokeWidth(2.2f * density);
        linePaint.setStyle(Paint.Style.STROKE);
        linePaint.setStrokeCap(Paint.Cap.ROUND);
        linePaint.setStrokeJoin(Paint.Join.ROUND);

        secondaryPaint.setColor(secondaryColor);
        secondaryPaint.setStrokeWidth(1.8f * density);
        secondaryPaint.setStyle(Paint.Style.STROKE);
        secondaryPaint.setStrokeCap(Paint.Cap.ROUND);

        fillPaint.setStyle(Paint.Style.FILL);

        labelPaint.setColor(Color.parseColor("#64748B"));
        labelPaint.setTextSize(10f * density);
    }

    public void configure(int primaryColor, float minY, float maxY, boolean autoScale, String unit) {
        this.lineColor = primaryColor;
        this.linePaint.setColor(primaryColor);
        this.minY = minY;
        this.maxY = maxY;
        this.autoScale = autoScale;
        this.unit = unit == null ? "" : unit;
        this.lastGradientHeight = -1;
        invalidate();
    }

    public void setSecondaryColor(int color) {
        this.secondaryColor = color;
        this.secondaryPaint.setColor(color);
    }

    public void setData(List<Float> primary, List<Float> secondary) {
        primaryValues.clear();
        if (primary != null) {
            primaryValues.addAll(primary);
        }
        secondaryValues.clear();
        if (secondary != null) {
            secondaryValues.addAll(secondary);
        }
        invalidate();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        int w = getWidth();
        int h = getHeight();
        if (w <= 0 || h <= 0) {
            return;
        }

        float padTop = getPaddingTop() + 14f;
        float padBottom = getPaddingBottom() + 8f;
        float padLeft = getPaddingLeft() + 4f;
        float padRight = getPaddingRight() + 4f;
        float chartW = Math.max(1f, w - padLeft - padRight);
        float chartH = Math.max(1f, h - padTop - padBottom);

        if (lastGradientHeight != h) {
            int topAlpha = Color.argb(72, Color.red(lineColor), Color.green(lineColor), Color.blue(lineColor));
            int botAlpha = Color.argb(0, Color.red(lineColor), Color.green(lineColor), Color.blue(lineColor));
            fillPaint.setShader(new LinearGradient(0, padTop, 0, h - padBottom, topAlpha, botAlpha, Shader.TileMode.CLAMP));
            lastGradientHeight = h;
        }

        // Draw 3 horizontal grid lines
        for (int i = 0; i <= 2; i++) {
            float y = padTop + (chartH * i / 2f);
            canvas.drawLine(padLeft, y, padLeft + chartW, y, gridPaint);
        }

        float effectiveMin = minY;
        float effectiveMax = maxY;
        if (autoScale) {
            float peak = 1f;
            for (float v : primaryValues) {
                if (v > peak) peak = v;
            }
            for (float v : secondaryValues) {
                if (v > peak) peak = v;
            }
            effectiveMin = 0f;
            effectiveMax = Math.max(10f, peak * 1.15f);
        }

        canvas.drawText(String.format(Locale.US, "%.0f%s", effectiveMax, unit), padLeft + 4f, padTop + 12f, labelPaint);

        drawSeries(canvas, primaryValues, linePath, fillPath, true, padLeft, padTop, chartW, chartH, effectiveMin, effectiveMax);
        if (!secondaryValues.isEmpty()) {
            drawSeries(canvas, secondaryValues, secondaryPath, null, false, padLeft, padTop, chartW, chartH, effectiveMin, effectiveMax);
        }
    }

    private void drawSeries(
            Canvas canvas,
            List<Float> values,
            Path strokePath,
            Path areaPath,
            boolean withFill,
            float left,
            float top,
            float chartW,
            float chartH,
            float effMin,
            float effMax) {
        int count = values.size();
        if (count < 2) {
            return;
        }
        strokePath.reset();
        if (withFill && areaPath != null) {
            areaPath.reset();
        }
        float range = Math.max(0.001f, effMax - effMin);
        float stepX = chartW / (count - 1);

        for (int i = 0; i < count; i++) {
            float x = left + i * stepX;
            float norm = Math.max(0f, Math.min(1f, (values.get(i) - effMin) / range));
            float y = top + chartH - (norm * chartH);
            if (i == 0) {
                strokePath.moveTo(x, y);
                if (withFill && areaPath != null) {
                    areaPath.moveTo(x, top + chartH);
                    areaPath.lineTo(x, y);
                }
            } else {
                strokePath.lineTo(x, y);
                if (withFill && areaPath != null) {
                    areaPath.lineTo(x, y);
                }
            }
        }
        if (withFill && areaPath != null) {
            areaPath.lineTo(left + (count - 1) * stepX, top + chartH);
            areaPath.close();
            canvas.drawPath(areaPath, fillPaint);
        }
        canvas.drawPath(strokePath, withFill ? linePaint : secondaryPaint);
    }
}

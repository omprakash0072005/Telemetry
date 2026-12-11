package com.laptop.commandcenter.ui;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.util.AttributeSet;
import android.view.View;
import android.view.animation.DecelerateInterpolator;

/**
 * Custom hardware-accelerated analog tachometer dial for landscape CPU and GPU gauges.
 */
public class AnalogGaugeView extends View {

    private static final float START_ANGLE = 140f;
    private static final float SWEEP_ANGLE = 260f;

    private final Paint bezelOuterPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint bezelInnerPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint dialBgPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint trackPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint dangerArcPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint activeArcPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint majorTickPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint minorTickPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint scaleTextPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint needlePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint hubFillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint hubRingPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint valueTextPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint labelTextPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

    private final RectF arcBounds = new RectF();
    private final RectF outerArcBounds = new RectF();

    private int accentColor = Color.parseColor("#00E5FF");
    private float animatedValue = 0f;
    private float targetValue = 0f;
    private String centerValueText = "N/A";
    private String centerLabelText = "LOAD";
    private ValueAnimator animator;

    public AnalogGaugeView(Context context) {
        super(context);
        init();
    }

    public AnalogGaugeView(Context context, AttributeSet attrs) {
        super(context, attrs);
        init();
    }

    public AnalogGaugeView(Context context, AttributeSet attrs, int defStyleAttr) {
        super(context, attrs, defStyleAttr);
        init();
    }

    private void init() {
        bezelOuterPaint.setStyle(Paint.Style.STROKE);
        bezelOuterPaint.setColor(Color.parseColor("#38475C"));

        bezelInnerPaint.setStyle(Paint.Style.STROKE);
        bezelInnerPaint.setColor(Color.parseColor("#1A2332"));

        dialBgPaint.setStyle(Paint.Style.FILL);
        dialBgPaint.setColor(Color.parseColor("#0B1018"));

        trackPaint.setStyle(Paint.Style.STROKE);
        trackPaint.setStrokeCap(Paint.Cap.ROUND);
        trackPaint.setColor(Color.parseColor("#1D283A"));

        dangerArcPaint.setStyle(Paint.Style.STROKE);
        dangerArcPaint.setStrokeCap(Paint.Cap.BUTT);
        dangerArcPaint.setColor(Color.parseColor("#992B2B"));

        activeArcPaint.setStyle(Paint.Style.STROKE);
        activeArcPaint.setStrokeCap(Paint.Cap.ROUND);
        activeArcPaint.setColor(accentColor);

        majorTickPaint.setStyle(Paint.Style.STROKE);
        majorTickPaint.setColor(Color.parseColor("#64748B"));

        minorTickPaint.setStyle(Paint.Style.STROKE);
        minorTickPaint.setColor(Color.parseColor("#334155"));

        scaleTextPaint.setTextAlign(Paint.Align.CENTER);
        scaleTextPaint.setColor(Color.parseColor("#94A3B8"));

        needlePaint.setStyle(Paint.Style.STROKE);
        needlePaint.setStrokeCap(Paint.Cap.ROUND);
        needlePaint.setColor(accentColor);

        hubFillPaint.setStyle(Paint.Style.FILL);
        hubFillPaint.setColor(Color.parseColor("#0D131D"));

        hubRingPaint.setStyle(Paint.Style.STROKE);
        hubRingPaint.setColor(accentColor);

        valueTextPaint.setTextAlign(Paint.Align.CENTER);
        valueTextPaint.setColor(Color.parseColor("#F8FAFC"));
        valueTextPaint.setTypeface(Typeface.create(Typeface.MONOSPACE, Typeface.BOLD));

        labelTextPaint.setTextAlign(Paint.Align.CENTER);
        labelTextPaint.setColor(Color.parseColor("#94A3B8"));
        labelTextPaint.setTypeface(Typeface.create(Typeface.DEFAULT, Typeface.BOLD));
    }

    public void configure(int accentColor, String labelText) {
        this.accentColor = accentColor;
        this.centerLabelText = labelText == null ? "LOAD" : labelText;
        activeArcPaint.setColor(accentColor);
        needlePaint.setColor(accentColor);
        hubRingPaint.setColor(accentColor);
        invalidate();
    }

    public void setGaugeValue(Double value, String formattedText) {
        this.centerValueText = formattedText == null ? "N/A" : formattedText;
        float clamped = value == null ? 0f : Math.max(0f, Math.min(100f, value.floatValue()));
        if (Math.abs(clamped - targetValue) < 0.05f) {
            animatedValue = clamped;
            targetValue = clamped;
            invalidate();
            return;
        }
        targetValue = clamped;
        if (animator != null) {
            animator.cancel();
        }
        animator = ValueAnimator.ofFloat(animatedValue, clamped);
        animator.setDuration(280);
        animator.setInterpolator(new DecelerateInterpolator());
        animator.addUpdateListener(anim -> {
            animatedValue = (float) anim.getAnimatedValue();
            invalidate();
        });
        animator.start();
    }

    @Override
    protected void onDetachedFromWindow() {
        super.onDetachedFromWindow();
        if (animator != null) {
            animator.cancel();
            animator = null;
        }
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        int w = getWidth();
        int h = getHeight();
        if (w <= 0 || h <= 0) {
            return;
        }

        float cx = w / 2f;
        float cy = h / 2f;
        float radius = Math.min(w, h) * 0.46f;
        if (radius <= 10f) {
            return;
        }

        // Dial background & double bezel ring
        canvas.drawCircle(cx, cy, radius, dialBgPaint);
        bezelOuterPaint.setStrokeWidth(Math.max(2f, radius * 0.025f));
        bezelInnerPaint.setStrokeWidth(Math.max(3f, radius * 0.045f));
        canvas.drawCircle(cx, cy, radius * 0.96f, bezelInnerPaint);
        canvas.drawCircle(cx, cy, radius * 0.99f, bezelOuterPaint);

        // Arc tracks
        float trackRadius = radius * 0.86f;
        float strokeW = Math.max(4f, radius * 0.075f);
        trackPaint.setStrokeWidth(strokeW);
        dangerArcPaint.setStrokeWidth(strokeW);
        activeArcPaint.setStrokeWidth(strokeW);

        arcBounds.set(cx - trackRadius, cy - trackRadius, cx + trackRadius, cy + trackRadius);
        canvas.drawArc(arcBounds, START_ANGLE, SWEEP_ANGLE, false, trackPaint);

        // Redline zone (80..100)
        float redStart = START_ANGLE + SWEEP_ANGLE * 0.80f;
        float redSweep = SWEEP_ANGLE * 0.20f;
        canvas.drawArc(arcBounds, redStart, redSweep, false, dangerArcPaint);

        // Active colored arc (0..animatedValue)
        if (animatedValue > 0.2f) {
            float valSweep = SWEEP_ANGLE * (animatedValue / 100f);
            canvas.drawArc(arcBounds, START_ANGLE, valSweep, false, activeArcPaint);
        }

        // Ticks & scale labels (0, 20, 40, 60, 80, 100)
        majorTickPaint.setStrokeWidth(Math.max(1.5f, radius * 0.02f));
        minorTickPaint.setStrokeWidth(Math.max(1f, radius * 0.012f));
        scaleTextPaint.setTextSize(Math.max(9f, radius * 0.125f));

        float tickOuter = radius * 0.78f;
        float majorInner = radius * 0.68f;
        float minorInner = radius * 0.73f;
        float labelRadius = radius * 0.56f;

        for (int step = 0; step <= 100; step += 10) {
            float angleDeg = START_ANGLE + (SWEEP_ANGLE * step / 100f);
            double rad = Math.toRadians(angleDeg);
            float cos = (float) Math.cos(rad);
            float sin = (float) Math.sin(rad);

            boolean isMajor = (step % 20 == 0);
            float inner = isMajor ? majorInner : minorInner;
            Paint p = isMajor ? majorTickPaint : minorTickPaint;
            if (step >= 80 && isMajor) {
                p.setColor(Color.parseColor("#EF4444"));
            } else if (isMajor) {
                p.setColor(Color.parseColor("#64748B"));
            }
            canvas.drawLine(
                    cx + inner * cos,
                    cy + inner * sin,
                    cx + tickOuter * cos,
                    cy + tickOuter * sin,
                    p
            );

            if (isMajor) {
                scaleTextPaint.setColor(step == 100
                        ? Color.parseColor("#EF4444")
                        : Color.parseColor("#94A3B8"));
                float tx = cx + labelRadius * cos;
                float ty = cy + labelRadius * sin + (scaleTextPaint.getTextSize() * 0.35f);
                canvas.drawText(String.valueOf(step), tx, ty, scaleTextPaint);
            }
        }

        // Needle
        float needleAngle = START_ANGLE + (SWEEP_ANGLE * animatedValue / 100f);
        double needleRad = Math.toRadians(needleAngle);
        float needleLen = radius * 0.72f;
        needlePaint.setStrokeWidth(Math.max(2f, radius * 0.032f));
        canvas.drawLine(
                cx,
                cy,
                cx + needleLen * (float) Math.cos(needleRad),
                cy + needleLen * (float) Math.sin(needleRad),
                needlePaint
        );

        // Center hub ring
        float hubR = Math.max(5f, radius * 0.11f);
        hubRingPaint.setStrokeWidth(Math.max(2f, radius * 0.032f));
        canvas.drawCircle(cx, cy, hubR, hubFillPaint);
        canvas.drawCircle(cx, cy, hubR, hubRingPaint);

        // Bottom value & label inside dial opening
        valueTextPaint.setTextSize(Math.max(14f, radius * 0.25f));
        labelTextPaint.setTextSize(Math.max(8f, radius * 0.11f));
        canvas.drawText(centerValueText, cx, cy + radius * 0.56f, valueTextPaint);
        canvas.drawText(centerLabelText, cx, cy + radius * 0.73f, labelTextPaint);
    }
}

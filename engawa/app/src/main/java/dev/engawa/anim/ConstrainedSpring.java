package dev.engawa.anim;

/**
 * Acceleration- and jerk-limited critically damped spring (Stage 4 Method G Port).
 * Pure Java, zero allocation per step. When {@code constrained} is false it behaves as the legacy V2
 * Spring; when true, acceleration and jerk (rate of change of acceleration) are bounded while velocity
 * and value are clamped so high-jerk 53x53 transitions stay smooth without shrinking motion amplitude.
 */
public final class ConstrainedSpring {
    public double value;
    public double velocity;
    public double acceleration;
    public double target;
    private final double stiffness, damping;
    private final double maxVelocity, maxAcceleration, maxJerk;
    private boolean constrained = true;

    public ConstrainedSpring(double initial, double stiffness, double damping) {
        this(initial, stiffness, damping, 36.0, 260.0, 3800.0);
    }

    public ConstrainedSpring(double initial, double stiffness, double damping,
                             double maxVelocity, double maxAcceleration, double maxJerk) {
        this.value = finite(initial, 0.0);
        this.target = this.value;
        this.stiffness = stiffness;
        this.damping = damping;
        this.maxVelocity = Math.max(0.01, maxVelocity);
        this.maxAcceleration = Math.max(0.01, maxAcceleration);
        this.maxJerk = Math.max(0.01, maxJerk);
    }

    public void setConstrained(boolean constrained) { this.constrained = constrained; }
    public boolean isConstrained() { return constrained; }
    public double maxVelocity() { return maxVelocity; }
    public double maxAcceleration() { return maxAcceleration; }
    public double maxJerk() { return maxJerk; }

    public double step(double dt, boolean useConstraints) {
        if (!(dt > 0.0) || !Double.isFinite(dt)) return value;
        double desired = (target - value) * stiffness - velocity * damping;
        if (!useConstraints) {
            velocity += desired * dt;
            value += velocity * dt;
            acceleration = desired;
        } else {
            desired = clamp(desired, -maxAcceleration, maxAcceleration);
            double maxDeltaAcc = maxJerk * dt;
            acceleration = clamp(desired, acceleration - maxDeltaAcc, acceleration + maxDeltaAcc);
            velocity = clamp(velocity + acceleration * dt, -maxVelocity, maxVelocity);
            value += velocity * dt;
        }
        if (!Double.isFinite(value) || !Double.isFinite(velocity) || !Double.isFinite(acceleration)) {
            value = finite(target, 0.0);
            velocity = 0.0;
            acceleration = 0.0;
        }
        return value;
    }

    public double step(double dt) { return step(dt, constrained); }

    public void setValue(double v) {
        value = finite(v, 0.0);
        target = value;
        velocity = 0.0;
        acceleration = 0.0;
    }

    public void reset(double v) {
        value = finite(v, 0.0);
        target = value;
        velocity = 0.0;
        acceleration = 0.0;
    }

    private static double finite(double v, double fallback) { return Double.isFinite(v) ? v : fallback; }
    private static double clamp(double v, double lo, double hi) { return v < lo ? lo : Math.min(v, hi); }
}

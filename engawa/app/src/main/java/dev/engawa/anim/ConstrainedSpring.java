package dev.engawa.anim;

/**
 * Stage 4 (S4-FIX-04 / S4-FIX-06) critically damped spring with acceleration and jerk limits,
 * plus smooth power soft-clamping above 1.0.
 *
 * <p>Eliminates high-jerk snapping (> 45,000 deg/s^3 or px/s^3) across rapid 53x53 action
 * transitions and emergency interrupts while preserving natural expressiveness and amplitude.</p>
 */
public final class ConstrainedSpring {
    public double value;
    public double velocity;
    public double acceleration;
    public double target;

    private final double omega;     // natural frequency (rad/s) for critical damping (zeta = 1.0)
    private final double maxAccel;  // maximum acceleration magnitude
    private final double maxJerk;   // maximum jerk magnitude (change of accel per second)

    public ConstrainedSpring(double initial, double omega, double maxAccel, double maxJerk) {
        this.value = initial;
        this.target = initial;
        this.omega = Math.max(1.0, omega);
        this.maxAccel = Math.max(1.0, maxAccel);
        this.maxJerk = Math.max(10.0, maxJerk);
    }

    /** Creates a critically damped spring matching a legacy stiffness value with safe accel/jerk caps. */
    public static ConstrainedSpring fromStiffness(double initial, double stiffness, double maxAccel, double maxJerk) {
        return new ConstrainedSpring(initial, Math.sqrt(Math.max(1.0, stiffness)), maxAccel, maxJerk);
    }

    public double step(double dtSec) {
        double dt = Math.max(1e-4, Math.min(0.05, dtSec));
        // Critically damped desired acceleration: a = omega^2 * (target - value) - 2 * omega * velocity
        double desiredAccel = omega * omega * (target - value) - 2.0 * omega * velocity;
        desiredAccel = clamp(desiredAccel, -maxAccel, maxAccel);

        // Enforce jerk limit: |da / dt| <= maxJerk
        double maxDeltaAccel = maxJerk * dt;
        double deltaAccel = clamp(desiredAccel - acceleration, -maxDeltaAccel, maxDeltaAccel);
        acceleration = clamp(acceleration + deltaAccel, -maxAccel, maxAccel);

        velocity += acceleration * dt;
        value += velocity * dt;

        if (!Double.isFinite(value) || !Double.isFinite(velocity) || !Double.isFinite(acceleration)) {
            value = target;
            velocity = 0.0;
            acceleration = 0.0;
        }
        return value;
    }

    public void setTarget(double t) {
        if (Double.isFinite(t)) this.target = t;
    }

    /** Continuous retargeting without zeroing velocity/acceleration (prevents loop-boundary jumps, S4-FIX-07). */
    public void blendTarget(double t, double alpha) {
        if (!Double.isFinite(t)) return;
        double a = clamp(alpha, 0.0, 1.0);
        this.target = this.target + (t - this.target) * a;
    }

    public void resetImmediate(double v) {
        this.value = v;
        this.target = v;
        this.velocity = 0.0;
        this.acceleration = 0.0;
    }

    /**
     * Stage 4 S4-FIX-06: smooth tanh compression above 1.0 so high emotionPower (e.g. 1.5)
     * never pushes eyes or mouth outside facial landmarks.
     */
    public static double softClampPower(double power) {
        if (!Double.isFinite(power) || power <= 0.0) return 0.0;
        if (power <= 1.0) return power;
        return 1.0 + 0.18 * Math.tanh((power - 1.0) * 1.4);
    }

    public static double clamp(double v, double lo, double hi) {
        return Math.max(lo, Math.min(hi, v));
    }
}

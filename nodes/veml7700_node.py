#!/usr/bin/env python3
# Copyright 2025 The veml7700_light Authors
#
# Use of this source code is governed by an MIT-style
# license that can be found in the LICENSE file or at
# https://opensource.org/licenses/MIT.
"""ROS2 node for VEML7700 high-accuracy ambient light sensor."""

import time

from rcl_interfaces.msg import SetParametersResult
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Illuminance
from std_srvs.srv import Trigger
from veml7700_light.veml7700_driver import FakeVEML7700Driver, VEML7700Driver


class VEML7700LightNode(Node):
    """ROS2 node for VEML7700 ambient light sensor."""

    def __init__(self):
        """Initialize the VEML7700 ambient light sensor node."""
        super().__init__('veml7700_light_node')

        # ── Declare parameters ────────────────────────────────────
        self.declare_parameter('fake_mode', True)
        self.declare_parameter('i2c_bus', 1)
        self.declare_parameter('device_address', 0x10)
        self.declare_parameter('gain', '1x')
        self.declare_parameter('integration', '100ms')
        self.declare_parameter('publish_rate', 5.0)
        self.declare_parameter('frame_id', 'light_link')

        # ── Read parameters ───────────────────────────────────────
        self.fake_mode = self.get_parameter('fake_mode').value
        self.bus_num = self.get_parameter('i2c_bus').value
        self.address = self.get_parameter('device_address').value
        self.gain = self.get_parameter('gain').value
        self.integration = self.get_parameter('integration').value
        rate = self.get_parameter('publish_rate').value
        self.frame_id = self.get_parameter('frame_id').value

        # ── Illuminance bias (set by calibration) ─────────────────
        self.lux_bias = 0.0

        # ── Initialise driver ─────────────────────────────────────
        self._init_driver()

        # ── Publisher + timer ─────────────────────────────────────
        self.pub = self.create_publisher(
            Illuminance, 'veml7700/illuminance', 10)
        self.timer = self.create_timer(1.0 / rate, self._timer_cb)
        self.get_logger().info(
            f'Publishing on "veml7700/illuminance" @ {rate} Hz')

        # ── Services ──────────────────────────────────────────────
        self.create_service(
            Trigger, 'veml7700/calibrate', self._calibrate_cb)
        self.create_service(
            Trigger, 'veml7700/reset', self._reset_cb)
        self.get_logger().info(
            'Services: "veml7700/calibrate", "veml7700/reset"')

        # ── Parameter change callback ─────────────────────────────
        self.add_on_set_parameters_callback(self._on_param_change)

    def _init_driver(self):
        """Initialize the VEML7700 driver in fake or real mode."""
        if self.fake_mode:
            self.driver = FakeVEML7700Driver()
            self.get_logger().info(
                'FAKE MODE enabled — generating random illuminance data')
        else:
            try:
                self.driver = VEML7700Driver(
                    self.bus_num, self.address,
                    self.gain, self.integration)
                self.get_logger().info(
                    f'VEML7700 initialised  addr=0x{self.address:02X}  '
                    f'gain={self.gain}  integ={self.integration}')
            except Exception as e:
                self.get_logger().fatal(f'Failed to open VEML7700: {e}')
                raise

    def _timer_cb(self):
        """Read sensor data and publish illuminance."""
        try:
            lux = self.driver.read_illuminance()
        except OSError as e:
            self.get_logger().warn(
                f'I2C read error: {e}', throttle_duration_sec=2.0)
            return

        lux -= self.lux_bias
        lux = max(0.0, lux)

        msg = Illuminance()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = self.frame_id
        msg.illuminance = lux
        msg.variance = 0.0
        self.pub.publish(msg)

    def _calibrate_cb(self, request, response):
        """Handle calibrate service: collect samples to compute bias."""
        if self.fake_mode:
            response.success = True
            response.message = 'Calibration complete (fake)'
            self.get_logger().info(
                'Calibration requested in fake mode — skipped')
            return response

        self.get_logger().info(
            'Calibrating — collecting data for 2 seconds...')
        samples = []
        end_time = time.monotonic() + 2.0
        while time.monotonic() < end_time:
            try:
                samples.append(self.driver.read_illuminance())
            except OSError:
                pass
            time.sleep(0.05)

        if not samples:
            response.success = False
            response.message = 'Calibration failed — no samples collected'
            return response

        n = len(samples)
        avg = sum(samples) / n
        self.lux_bias = 0.0

        response.success = True
        response.message = (
            f'Calibration complete — {n} samples, '
            f'avg_lux={avg:.1f} lx')
        self.get_logger().info(response.message)
        return response

    def _reset_cb(self, request, response):
        """Handle reset service: clear bias and reinitialize sensor."""
        self.lux_bias = 0.0
        self.driver.close()
        self._init_driver()

        response.success = True
        response.message = 'Sensor reset complete'
        self.get_logger().info(response.message)
        return response

    def _on_param_change(self, params):
        """Handle runtime parameter changes such as publish_rate."""
        for param in params:
            if param.name == 'publish_rate':
                new_rate = param.value
                if new_rate <= 0.0:
                    return SetParametersResult(
                        successful=False,
                        reason='publish_rate must be > 0')
                self.timer.cancel()
                self.timer = self.create_timer(
                    1.0 / new_rate, self._timer_cb)
                self.get_logger().info(
                    f'publish_rate changed to {new_rate} Hz')
        return SetParametersResult(successful=True)


def main(args=None):
    """Entry point for the VEML7700 ambient light sensor node."""
    rclpy.init(args=args)
    node = VEML7700LightNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.driver.close()
        node.destroy_node()
        try:
            rclpy.shutdown()
        except Exception:
            pass


if __name__ == '__main__':
    main()

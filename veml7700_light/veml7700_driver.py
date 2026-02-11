# Copyright 2025 The veml7700_light Authors
#
# Use of this source code is governed by an MIT-style
# license that can be found in the LICENSE file or at
# https://opensource.org/licenses/MIT.
"""VEML7700 high-accuracy ambient light sensor driver (I2C)."""

import random
import time


class FakeVEML7700Driver:
    """Fake driver generating random illuminance data without hardware."""

    def __init__(self, **kwargs):
        """Initialize fake driver (no hardware needed)."""
        self._base = 350.0

    def read_illuminance(self):
        """Return illuminance in lux."""
        self._base += random.gauss(0.0, 5.0)
        self._base = max(0.0, min(120000.0, self._base))
        return self._base + random.gauss(0.0, 2.0)

    def read_white(self):
        """Return white channel raw count."""
        return max(0.0, 400.0 + random.gauss(0.0, 10.0))

    def close(self):
        """Release resources (no-op for fake driver)."""


class VEML7700Driver:
    """I2C driver for VEML7700 high-accuracy ambient light sensor."""

    # Command registers
    REG_ALS_CONF = 0x00
    REG_ALS_WH = 0x01
    REG_ALS_WL = 0x02
    REG_PSM = 0x03
    REG_ALS = 0x04
    REG_WHITE = 0x05

    # Gain settings (bits 12:11 of ALS_CONF)
    _GAIN = {
        '1x': (0x0000, 1.0),
        '2x': (0x0800, 2.0),
        '1/8x': (0x1000, 0.125),
        '1/4x': (0x1800, 0.25),
    }

    # Integration time settings (bits 9:6 of ALS_CONF)
    _INTEG = {
        '25ms': (0x0300, 25.0),
        '50ms': (0x0200, 50.0),
        '100ms': (0x0000, 100.0),
        '200ms': (0x0040, 200.0),
        '400ms': (0x0080, 400.0),
        '800ms': (0x00C0, 800.0),
    }

    # Base resolution at gain=1x, integration=100ms: 0.0576 lux/count
    _BASE_RES = 0.0576

    def __init__(self, bus: int = 1, address: int = 0x10,
                 gain: str = '1x', integration: str = '100ms'):
        """Initialize VEML7700 driver on given I2C bus."""
        from smbus2 import SMBus

        self.address = address
        self.bus = SMBus(bus)

        if gain not in self._GAIN:
            raise ValueError(
                f'Invalid gain: {gain}. '
                f'Choose from {list(self._GAIN)}')
        if integration not in self._INTEG:
            raise ValueError(
                f'Invalid integration: {integration}. '
                f'Choose from {list(self._INTEG)}')

        gain_bits, gain_val = self._GAIN[gain]
        integ_bits, integ_ms = self._INTEG[integration]

        # Resolution scales inversely with gain and integration time
        self._resolution = self._BASE_RES / (gain_val * (integ_ms / 100.0))

        # Build configuration: gain | integration | power on (SD=0)
        conf = gain_bits | integ_bits
        conf_lo = conf & 0xFF
        conf_hi = (conf >> 8) & 0xFF
        self.bus.write_i2c_block_data(
            self.address, self.REG_ALS_CONF, [conf_lo, conf_hi])

        # Wait for first integration cycle
        time.sleep(integ_ms / 1000.0 + 0.010)

    def _read_word(self, reg):
        """Read 16-bit little-endian value from a register."""
        data = self.bus.read_i2c_block_data(self.address, reg, 2)
        return data[1] << 8 | data[0]

    def read_illuminance(self):
        """Read ambient light in lux with high-lux correction."""
        raw = self._read_word(self.REG_ALS)
        lux = raw * self._resolution

        # High-lux correction (Vishay application note)
        if lux > 1000.0:
            lux = (
                6.0135e-13 * lux ** 4
                - 9.3924e-09 * lux ** 3
                + 8.1488e-05 * lux ** 2
                + 1.0023 * lux
            )

        return max(0.0, lux)

    def read_white(self):
        """Read white channel raw count."""
        return float(self._read_word(self.REG_WHITE))

    def close(self):
        """Shut down the sensor and release the I2C bus."""
        try:
            # Set ALS_SD bit (bit 0) to shut down
            self.bus.write_i2c_block_data(
                self.address, self.REG_ALS_CONF, [0x01, 0x00])
        except OSError:
            pass
        self.bus.close()

"""
Thrust & Power Prediction Engine.
Fuses acoustic propeller RPM, electrical ratings (Voltage, Current),
and propeller aerodynamic coefficients using Blade Element Momentum (BEM)
and actuator disk theory.
"""

from dataclasses import dataclass
from typing import Optional
import numpy as np
from core.prop_database import PropellerSpec, PROPELLER_PRESETS


@dataclass
class ThrustPrediction:
    thrust_grams: float
    thrust_newtons: float
    thrust_oz: float
    electrical_power_w: float
    mechanical_power_w: float
    aerodynamic_power_w: float
    efficiency_gpw: float  # Grams of thrust per Watt (g/W)
    torque_nm: float  # Motor torque in N*m
    rpm: float
    voltage: float
    current: float
    power_factor_consistency: float  # Ratio of P_aero to P_shaft (1.0 = perfect match)


class ThrustPredictor:
    """
    Predicts thrust and efficiency of a BLDC motor from acoustic RPM
    and electrical measurements (Voltage, Current).
    """

    def __init__(
        self,
        prop_spec: Optional[PropellerSpec] = None,
        air_density: float = 1.225,  # kg/m^3 (sea level, 15°C)
        motor_efficiency: float = 0.78,  # Typical BLDC motor efficiency under load
        motor_kv: Optional[float] = 1000.0,
        motor_resistance: float = 0.08,  # Internal resistance in Ohms
        figure_of_merit: float = 0.70,  # Propeller static hover Figure of Merit
    ):
        self.prop_spec = prop_spec or PROPELLER_PRESETS["1045 (10x4.5 2-Blade)"]
        self.air_density = air_density
        self.motor_efficiency = motor_efficiency
        self.motor_kv = motor_kv
        self.motor_resistance = motor_resistance
        self.figure_of_merit = figure_of_merit

    def set_propeller(self, prop_spec: PropellerSpec):
        """Update current propeller specification."""
        self.prop_spec = prop_spec

    def set_parameters(
        self,
        air_density: Optional[float] = None,
        motor_efficiency: Optional[float] = None,
        motor_kv: Optional[float] = None,
        motor_resistance: Optional[float] = None,
    ):
        """Update environmental and motor electrical parameters."""
        if air_density is not None and air_density > 0:
            self.air_density = air_density
        if motor_efficiency is not None:
            self.motor_efficiency = max(0.1, min(0.98, motor_efficiency))
        if motor_kv is not None:
            self.motor_kv = motor_kv
        if motor_resistance is not None:
            self.motor_resistance = max(0.001, motor_resistance)

    def predict(
        self,
        rpm: float,
        voltage: float,
        current: float
    ) -> ThrustPrediction:
        """
        Calculate thrust and electrical performance metrics.

        Args:
            rpm: Rotational speed (rev/min).
            voltage: Supply/Motor voltage (Volts).
            current: Current draw (Amperes).

        Returns:
            ThrustPrediction containing thrust in grams/N, power, efficiency, and torque.
        """
        rpm = max(0.0, float(rpm))
        v = max(0.0, float(voltage))
        i = max(0.0, float(current))

        # Electrical power (Watts)
        p_elec = v * i

        # Mechanical shaft power delivered by motor
        p_shaft = p_elec * self.motor_efficiency

        # Propeller geometry
        d_m = self.prop_spec.diameter_m
        ct = self.prop_spec.ct
        cp = self.prop_spec.cp
        rho = self.air_density
        disk_area = (np.pi * (d_m ** 2)) / 4.0

        t_newtons = 0.0

        if rpm > 50.0:
            # Rotational frequency in rev/s
            n = rpm / 60.0
            omega = (2.0 * np.pi * rpm) / 60.0

            # 1. Aerodynamic Thrust: T = Ct * rho * n^2 * D^4
            t_aero = ct * rho * (n ** 2) * (d_m ** 4)

            # 2. Aerodynamic Power required: P_aero = Cp * rho * n^3 * D^5
            p_aero = cp * rho * (n ** 3) * (d_m ** 5)

            # 3. Electrical / Momentum theory upper bound check
            if p_shaft > 0.5:
                # Actuator disk momentum theory: T_ideal = (2 * rho * A * P_shaft^2)^(1/3)
                t_momentum_ideal = (2.0 * rho * disk_area * (p_shaft ** 2)) ** (1.0 / 3.0)
                t_elec_expected = self.figure_of_merit * t_momentum_ideal

                # Sensor fusion: weight acoustic aerodynamic thrust heavily,
                # bounded gracefully by electrical power availability
                t_newtons = 0.85 * t_aero + 0.15 * t_elec_expected
            else:
                t_newtons = t_aero

            # Shaft torque: Torque = P_shaft / omega or P_aero / omega
            power_for_torque = max(p_aero, p_shaft)
            torque_nm = power_for_torque / max(1.0, omega)

            # Consistency ratio between aerodynamic demand and electrical supply
            if p_shaft > 1.0:
                consistency = p_aero / p_shaft
            else:
                consistency = 1.0

        elif p_elec > 1.0:
            # Fallback when acoustic sound is silent/missed but electrical power is on:
            # Estimate thrust from actuator disk momentum theory using P_elec
            t_ideal = (2.0 * rho * disk_area * (p_shaft ** 2)) ** (1.0 / 3.0)
            t_newtons = self.figure_of_merit * t_ideal

            # Estimate RPM from power & Cp: n = (P / (Cp * rho * D^5))^(1/3)
            if cp > 0 and d_m > 0:
                est_n = (p_shaft / (cp * rho * (d_m ** 5))) ** (1.0 / 3.0)
                rpm = est_n * 60.0

            omega = (2.0 * np.pi * max(10.0, rpm)) / 60.0
            torque_nm = p_shaft / omega
            p_aero = p_shaft
            consistency = 1.0
        else:
            t_newtons = 0.0
            p_aero = 0.0
            torque_nm = 0.0
            consistency = 1.0

        # Convert Newtons to Grams-force (1 N = 101.9716 g)
        thrust_grams = t_newtons * (1000.0 / 9.80665)
        # Convert Grams to Ounces (1 g = 0.035274 oz)
        thrust_oz = thrust_grams * 0.035274

        # Specific Thrust Efficiency: Grams per Watt (g/W)
        if p_elec > 0.2:
            efficiency_gpw = thrust_grams / p_elec
        else:
            efficiency_gpw = 0.0

        return ThrustPrediction(
            thrust_grams=round(max(0.0, thrust_grams), 1),
            thrust_newtons=round(max(0.0, t_newtons), 3),
            thrust_oz=round(max(0.0, thrust_oz), 2),
            electrical_power_w=round(p_elec, 2),
            mechanical_power_w=round(p_shaft, 2),
            aerodynamic_power_w=round(p_aero, 2),
            efficiency_gpw=round(efficiency_gpw, 2),
            torque_nm=round(torque_nm, 4),
            rpm=round(rpm, 1),
            voltage=round(v, 2),
            current=round(i, 2),
            power_factor_consistency=round(consistency, 2),
        )

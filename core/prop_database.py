"""
Propeller Database and Aerodynamic Characteristics.
Contains standard presets for popular BLDC motor drone and RC propellers
along with aerodynamic thrust and power coefficients (Ct, Cp).
"""

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class PropellerSpec:
    name: str
    diameter_inch: float
    pitch_inch: float
    blades: int
    ct: float  # Thrust coefficient (non-dimensional)
    cp: float  # Power coefficient (non-dimensional)
    description: str

    @property
    def diameter_m(self) -> float:
        """Diameter in meters."""
        return self.diameter_inch * 0.0254

    @property
    def pitch_m(self) -> float:
        """Pitch in meters."""
        return self.pitch_inch * 0.0254


# Standard aerodynamic coefficients calibrated against UIUC / APC Wind Tunnel Propeller Data
PROPELLER_PRESETS: Dict[str, PropellerSpec] = {
    "1045 (10x4.5 2-Blade)": PropellerSpec(
        name="1045 (10x4.5 2-Blade)",
        diameter_inch=10.0,
        pitch_inch=4.5,
        blades=2,
        ct=0.112,
        cp=0.048,
        description="Standard 10-inch propeller commonly paired with 2212 / 920-1000KV motors."
    ),
    "9045 (9x4.5 2-Blade)": PropellerSpec(
        name="9045 (9x4.5 2-Blade)",
        diameter_inch=9.0,
        pitch_inch=4.5,
        blades=2,
        ct=0.108,
        cp=0.046,
        description="Standard 9-inch propeller for 2212 / 2216 motors on 3S/4S."
    ),
    "8045 (8x4.5 2-Blade)": PropellerSpec(
        name="8045 (8x4.5 2-Blade)",
        diameter_inch=8.0,
        pitch_inch=4.5,
        blades=2,
        ct=0.105,
        cp=0.044,
        description="Standard 8-inch propeller for 1400KV motors."
    ),
    "5045 (5x4.5 2-Blade)": PropellerSpec(
        name="5045 (5x4.5 2-Blade)",
        diameter_inch=5.0,
        pitch_inch=4.5,
        blades=2,
        ct=0.115,
        cp=0.052,
        description="5-inch 2-blade propeller for 2205 / 2306 high-KV racing motors."
    ),
    "5045x3 (5x4.5 3-Blade)": PropellerSpec(
        name="5045x3 (5x4.5 3-Blade)",
        diameter_inch=5.0,
        pitch_inch=4.5,
        blades=3,
        ct=0.138,
        cp=0.068,
        description="Standard 5-inch 3-blade propeller for FPV drones."
    ),
    "5030 (5x3.0 2-Blade)": PropellerSpec(
        name="5030 (5x3.0 2-Blade)",
        diameter_inch=5.0,
        pitch_inch=3.0,
        blades=2,
        ct=0.098,
        cp=0.038,
        description="Lightweight 5-inch prop for beginner mini quads."
    ),
    "6040 (6x4.0 2-Blade)": PropellerSpec(
        name="6040 (6x4.0 2-Blade)",
        diameter_inch=6.0,
        pitch_inch=4.0,
        blades=2,
        ct=0.102,
        cp=0.042,
        description="6-inch prop for long-range mini quads / fixed-wing."
    ),
    "7040 (7x4.0 2-Blade)": PropellerSpec(
        name="7040 (7x4.0 2-Blade)",
        diameter_inch=7.0,
        pitch_inch=4.0,
        blades=2,
        ct=0.106,
        cp=0.045,
        description="7-inch prop for medium-range drones."
    ),
    "1147 (11x4.7 Slow Fly)": PropellerSpec(
        name="1147 (11x4.7 Slow Fly)",
        diameter_inch=11.0,
        pitch_inch=4.7,
        blades=2,
        ct=0.125,
        cp=0.056,
        description="11-inch slow-fly propeller for aerial photography."
    ),
    "1245 (12x4.5 2-Blade)": PropellerSpec(
        name="1245 (12x4.5 2-Blade)",
        diameter_inch=12.0,
        pitch_inch=4.5,
        blades=2,
        ct=0.120,
        cp=0.053,
        description="12-inch heavy-lift prop for low KV (e.g. 600-800KV) motors."
    ),
}


def get_preset_names() -> List[str]:
    """Return list of available preset names."""
    return list(PROPELLER_PRESETS.keys())


def get_preset(name: str) -> Optional[PropellerSpec]:
    """Retrieve a preset by name."""
    return PROPELLER_PRESETS.get(name)


def estimate_coefficients(diameter_inch: float, pitch_inch: float, blades: int = 2) -> (float, float):
    """
    Estimate Ct (thrust coeff) and Cp (power coeff) empirically
    from propeller geometry (diameter, pitch, blade count) based on
    classical actuator / blade element regression for small UAV props.
    """
    if diameter_inch <= 0:
        return 0.10, 0.045
    pitch_ratio = max(0.2, min(1.2, pitch_inch / diameter_inch))
    blade_factor = (blades / 2.0) ** 0.65

    # Empirical regression equations matching experimental wind tunnel static data
    ct = (0.055 + 0.125 * pitch_ratio) * blade_factor
    cp = (0.015 + 0.080 * (pitch_ratio ** 1.3)) * (blade_factor ** 1.1)

    return round(float(ct), 4), round(float(cp), 4)


def create_custom_spec(
    diameter_inch: float,
    pitch_inch: float,
    blades: int = 2,
    custom_ct: Optional[float] = None,
    custom_cp: Optional[float] = None
) -> PropellerSpec:
    """Create a custom PropellerSpec, optionally auto-calculating Ct and Cp."""
    est_ct, est_cp = estimate_coefficients(diameter_inch, pitch_inch, blades)
    final_ct = custom_ct if (custom_ct is not None and custom_ct > 0) else est_ct
    final_cp = custom_cp if (custom_cp is not None and custom_cp > 0) else est_cp

    name = f"Custom {diameter_inch:g}x{pitch_inch:g} ({blades}-Blade)"
    return PropellerSpec(
        name=name,
        diameter_inch=diameter_inch,
        pitch_inch=pitch_inch,
        blades=blades,
        ct=final_ct,
        cp=final_cp,
        description=f"Custom propeller spec: {diameter_inch}x{pitch_inch}, {blades} blades."
    )

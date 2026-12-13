# Battery chemistry mission comparison

All profiles use the same mission, Rule-Based EMS, 110 kW turbine, 100 kW generator, 65 kW battery ceiling and 80 kg fuel load. Packs are sized to approximately 100 V and 24 kWh. Cell values are representative configurable assumptions, not supplier guarantees.

| Profile | Pack | Energy (kWh) | Pack mass (kg) | Endurance (h) | Fuel (kg) | Max temp (°C) | Aircraft mass (kg) | Success |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| NMC 18650 3.0Ah representative | 28S79P | 23.89 | 122.1 | 2.861 | 72.71 | 44.8 | 971.1 | Yes |
| NMC 21700 5.0Ah representative | 28S48P | 24.19 | 108.2 | 2.861 | 72.73 | 48.2 | 957.2 | Yes |
| LFP prismatic 20Ah representative | 31S12P | 23.81 | 136.9 | 2.857 | 72.69 | 38.2 | 985.9 | Yes |
| LiPo pouch 10Ah representative | 27S24P | 23.98 | 111.8 | 2.859 | 72.67 | 36.0 | 960.8 | Yes |

The modeled endurance and fuel use are close at matched nominal energy; pack mass and thermal response differ more. The LFP profile is heaviest in this chosen representative set, while the LFP pack runs cooler. These results are comparative model outputs only; they do not demonstrate flight performance or battery qualification.

Detailed telemetry and assumptions are in `battery_chemistry_comparison.csv`.

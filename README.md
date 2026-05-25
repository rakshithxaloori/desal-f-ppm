# README-First Desalination Cost Curves

This project compares reverse-osmosis desalination plant total CAPEX and annual
OPEX as a function of feed-water salt concentration in parts per million (ppm).
It creates two separate cost graphs and a CSV with the physical variables and
line-item costs behind every modeled ppm point.

The model is a physics-informed screening estimate, not a vendor quote. It is
intended for comparing trends as salinity changes, with assumptions kept
explicit in `src/desal_cost_curves.py`.

## Setup

Create and use a local virtual environment:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
```

The `.venv` directory is local and ignored by git.

## Run

Generate the default 100,000 m3/day plant curves:

```bash
.venv/bin/python src/desal_cost_curves.py --capacity-m3-day 100000 --min-ppm 1000 --max-ppm 70000 --points 200 --out-dir outputs
```

Output files:

- `outputs/capex_vs_feed_ppm.png`
- `outputs/opex_vs_feed_ppm.png`
- `outputs/desal_cost_curve_data.csv`

## Model Plan

The script computes salinity-dependent recovery, feed flow, brine flow, osmotic
pressure, required membrane pressure, membrane area, pump power, annual
production, CAPEX line items, OPEX line items, and total costs.

Default assumptions:

- Product capacity: `100,000 m3/day`
- Availability: `92%`
- Electricity price: `$0.10/kWh`
- Feed salinity range: `1,000-70,000 ppm`
- Recovery: `85%` at `1,000 ppm`, `45%` at `35,000 ppm`, `30%` at `70,000 ppm`
- Technology: reverse osmosis
- Currency: nominal USD
- Excluded costs: financing, land, permitting, taxes, and product-water distribution

## Data Sources and Calibration

There is no hidden plant-cost dataset in this repository. The script uses
editable engineering assumptions chosen to produce a physics-informed screening
curve. Those assumptions are calibrated against the public references below.

| Model input or structure | Source basis |
| --- | --- |
| `35,000 ppm` seawater reference | The U.S. Geological Survey describes seawater salinity as about `35 parts per thousand`, equivalent to roughly `3.5%` dissolved salts. See [USGS Water Science School: Why is the ocean salty?](https://www.usgs.gov/faqs/why-ocean-salty-0). |
| Feed salinity range and recovery trend | The Texas Water Development Board lists typical salinity levels including brackish groundwater at `1,000-10,000 mg/L`, ocean water at `35,000 mg/L`, and brine wells at `125,000 mg/L`; it also states that RO recovery depends on source-water TDS, with lower TDS allowing higher recovery. See [Review of Concentrate Management for Desalination Plants in Texas](https://www.twdb.texas.gov/publications/reports/other_reports/doc/Review-of-Concentrate-Management-for-Desalination-Plants-in-Texas-August-2023.pdf). |
| Seawater RO pressure and recovery bounds | A South Florida Water Management District support document reproduces AWWA RO operating ranges: seawater RO feed-water TDS `10,000-50,000 mg/L`, pressure `800-1,500 psi`, and recovery `15-55%`. The model's pressure and recovery curves are kept inside those screening ranges. See [KBWSP Support Document, Chapter 9: Water Quality and Treatment](https://www.sfwmd.gov/sites/default/files/documents/kb_sup_allwplates.pdf). |
| Specific energy check | A review of SWRO energy use reports a theoretical minimum of about `1.07 kWh/m3` for `35,000 mg/L` seawater at `50%` recovery, with reported SWRO process energy around `2.5-4.0 kWh/m3` and full real-scale plants including pre/post-treatment around `3.5-4.5 kWh/m3`. The default model gives `2.85 kWh/m3` at `35,000 ppm`, so it is best read as process-level energy plus simple auxiliary loads, not a complete site electrical audit. See [A comprehensive review of energy consumption of seawater reverse osmosis desalination plants](https://www.sciencedirect.com/science/article/abs/pii/S030626191931339X). |
| Cost categories | NREL summarizes desalination production cost drivers as capital investment, O&M, and energy cost; the model uses those categories and expands them into plant line items. See [NREL: Energy Consumption and Water Production Cost of Conventional and Renewable-Energy-Powered Desalination Processes](https://research-hub.nrel.gov/en/publications/energy-consumption-and-water-production-cost-of-conventional-and--2). |
| RO membrane-area and replacement structure | WaterTAP's RO costing documentation makes membrane capital cost a function of membrane area and calculates annual membrane replacement from membrane cost, area, and replacement frequency. The model follows that structure with its own editable unit costs. See [WaterTAP Reverse Osmosis Costing Method](https://watertap.readthedocs.io/en/1.4.0/technical_reference/costing/reverse_osmosis.html). |
| Budget-level CAPEX/OPEX framing | Voutchkov's desalination cost-estimating text is used as the high-level basis for separating direct and indirect capital costs, fixed and variable O&M, and total water-production cost. The numeric coefficients in this repo are not copied from the book. See [Desalination Project Cost Estimating and Management](https://books.google.com/books/about/Desalination_Project_Cost_Estimating_and.html?id=hfZ1DwAAQBAJ). |

The current cost coefficients are therefore assumptions, not measured vendor
quotes. For investment-grade use, replace the default unit costs with vendor
quotes, project-specific intake/outfall costs, local labor and electricity
rates, actual feed-water chemistry, permitting requirements, and brine-disposal
constraints.

## Physics and Operations

The model treats ppm as total dissolved solids and estimates osmotic pressure
with a simple seawater-calibrated factor. It then calculates required membrane
pressure from the average of feed and concentrate osmotic pressure plus a
hydraulic allowance. Pump power is calculated from pressure and flow, with an
energy recovery credit from pressurized brine.

Recovery decreases as feed salinity rises, so the same product capacity requires
more feed flow and creates more brine at high ppm. Membrane flux also decreases
with salinity, increasing required membrane area.

## CAPEX Line Items

- Intake and feed conveyance: scales with feed flow and salinity materials stress.
- Pretreatment: scales with feed flow, salinity, and lower-recovery scaling stress.
- High-pressure pumps: scales with feed flow and required pressure.
- Energy recovery devices: scales with brine flow and pressure.
- RO racks, vessels, and skids: scales with membrane area and pressure class.
- Post-treatment and product handling: scales with product capacity.
- Electrical, controls, civil, and installation: percentage adders on direct equipment.

## OPEX Line Items

- Electricity: calculated from pump power, auxiliary pumping, operating hours, and price.
- Membrane replacement: annualized from membrane area, pressure wear, and replacement interval.
- Chemicals and antiscalant: scales with feed flow and salinity/scaling stress.
- Cartridge/filter media: scales with feed flow and salinity.
- Labor: scales with plant capacity.
- Routine maintenance: percentage of total CAPEX.
- Brine management: scales with brine flow and salinity.
- Fixed operating overhead: percentage of total CAPEX.

## CLI Options

```bash
.venv/bin/python src/desal_cost_curves.py \
  --capacity-m3-day 100000 \
  --min-ppm 1000 \
  --max-ppm 70000 \
  --points 200 \
  --out-dir outputs \
  --availability 0.92 \
  --electricity-price-usd-kwh 0.10 \
  --low-recovery 0.85 \
  --seawater-recovery 0.45 \
  --high-recovery 0.30
```

## Tests

Run the checks with the local virtual environment:

```bash
.venv/bin/python -m compileall src tests
.venv/bin/python -m unittest
.venv/bin/python src/desal_cost_curves.py
```

The tests verify:

- Cost and physical outputs are positive and finite across the salinity range.
- Feed flow rises as recovery falls.
- Required pressure and electricity cost increase with ppm.
- CAPEX and OPEX totals equal the sum of their line items.
- The 35,000 ppm seawater specific energy is in a plausible RO range.
- The CLI creates both PNG graphs and the CSV.

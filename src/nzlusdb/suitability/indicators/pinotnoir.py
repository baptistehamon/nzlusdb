"""Pinot noir suitability climate indicators."""

import argparse

import lsapy.standardize as lstd
import xarray as xr
import xclim
from xclim.compute.helpers import make_hourly_temperature
from xclim.core.calendar import select_time
from xclim.indicators import atmos

from nzlusdb.core import indicators
from nzlusdb.core.climdataset import climateDS, climdata
from nzlusdb.suitability.indicators import INDICATORPATH, LoopOverYearsWithPath
from nzlusdb.utils import write_netcdf

xclim.set_options(as_dataset=False)


# Define indicators
@climdata
def day_budbreak(data):
    """Day of budbreak."""
    return atmos.degree_days_exceedance_date(
        data,
        thresh="10 degC",
        sum_thresh="57 K days",
        condition=">=",
        after_date="07-01",
        never_reached="06-30",
        freq="YS-JUL",
    ).astype("float32")


@climdata
def flowering(data):
    """Day of flowering."""
    return atmos.degree_days_exceedance_date(
        data,
        thresh="0 degC",
        sum_thresh="1219 K days",
        condition=">=",
        after_date="08-29",
        never_reached="06-30",
        freq="YS-JUL",
    ).astype("float32")


@climdata
def veraison(data):
    """Day of veraison."""
    return atmos.degree_days_exceedance_date(
        data,
        thresh="0 degC",
        sum_thresh="2511 K days",
        condition=">=",
        after_date="08-29",
        never_reached="06-30",
        freq="YS-JUL",
    ).astype("float32")


@climdata
def ripeness(data):
    """Day of ripeness."""
    return atmos.degree_days_exceedance_date(
        data,
        thresh="0 degC",
        sum_thresh="2838 K days",
        condition=">=",
        after_date="09-29",
        never_reached="06-30",
        freq="YS-JUL",
    ).astype("float32")


@climdata
def chilling_hours(data, tmp_files=True, year_break=None):
    """Chilling hours between Jun 1 and Aug 31."""

    def _yearly_chilling_hours(data):
        # keep only relevant time period to compute hourly temperature
        data = select_time(data, date_bounds=("06-01", "08-31"), drop=True)
        tas = make_hourly_temperature(data["tasmin"], data["tasmax"]).astype("float32")
        return indicators.chilling_hours(tas, high="7 degC", date_bounds=("06-01", "08-31"), freq="YS-JUN").astype(
            "float32"
        )

    # rename lat/lon if needed for 5km data
    data = data.rename({"latitude": "lat", "longitude": "lon"}) if "latitude" in data.coords else data
    loop = LoopOverYearsWithPath(
        data, _yearly_chilling_hours, freq="YS-JUN", filename="tmp_cherry_chill_units_<YEAR>.nc"
    )
    ch = loop("chilling_hours", tmp_files=tmp_files, year_break=year_break)
    return ch, loop


@climdata
def frost_survival(data, dbb, veraison, tmp_files=True, year_break=None):
    """Frost survival from budbreak to veraison."""

    def _yearly_fsg(data, dbb, veraison):
        return indicators.frost_survival(
            data, func=lstd.logistic, fparams={"a": 1.099, "b": -1.7}, freq="YS-JUL", doy_bounds=(dbb, veraison)
        )

    loop = LoopOverYearsWithPath(data, _yearly_fsg, freq="YS-JUL", filename="tmp_pinotnoir_frost_survival_<YEAR>.nc")
    fsg = loop(dbb=dbb, veraison=veraison, varname="frost_survival", tmp_files=tmp_files, year_break=year_break)
    return fsg, loop


@climdata
def heat_survival(data, veraison, ripeness, tmp_files=True, year_break=None):
    """Heat survival from veraison to ripeness."""

    def _yearly_hsg(data, veraison, ripeness):
        return indicators.heat_survival(
            data, func=lstd.logistic, fparams={"a": -0.3213, "b": 52}, freq="YS-JUL", doy_bounds=(veraison, ripeness)
        )

    loop = LoopOverYearsWithPath(data, _yearly_hsg, freq="YS-JUL", filename="tmp_pinotnoir_heat_survival_<YEAR>.nc")
    hsg = loop(
        veraison=veraison, ripeness=ripeness, varname="heat_survival", tmp_files=tmp_files, year_break=year_break
    )
    return hsg, loop


@climdata
def prcptot(data):
    """Total precipitation between Mar 1 and Apr 30."""
    data = data.sel(time=slice("1960-07-01", "1963-06-30"))
    return indicators.precip_accumulation(data, freq="YS-JUL", date_bounds=("03-01", "04-30"))


def compute(resolution="5km"):  # noqa: PLR0912, PLR0914, PLR0915
    """Compute and save all Pinot noir climate indicators."""
    if isinstance(resolution, str):
        resolution = [resolution]

    for res in resolution:
        climDS = climateDS[f"nzlusdb_{res}"]

        for scen in climDS.scenario:
            # PHENOLOGY
            # Day of Budbreak
            fname = f"pinotnoir_day-budbreak_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                dbb = day_budbreak(
                    climDS,
                    scen,
                    "tas",
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")} if climDS.res == "5km" else None,
                )
                write_netcdf(dbb, INDICATORPATH / fname, progressbar=True, verbose=True)
            dbb = xr.open_dataarray(INDICATORPATH / fname)

            # Day of Flowering
            fname = f"pinotnoir_flowering_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                flow = flowering(
                    climDS,
                    scen,
                    "tas",
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")} if climDS.res == "5km" else None,
                )
                write_netcdf(flow, INDICATORPATH / fname, progressbar=True, verbose=True)
            flow = xr.open_dataarray(INDICATORPATH / fname)

            # Day of Veraison
            fname = f"pinotnoir_veraison_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                ver = veraison(
                    climDS,
                    scen,
                    "tas",
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")} if climDS.res == "5km" else None,
                )
                write_netcdf(ver, INDICATORPATH / fname, progressbar=True, verbose=True)
            ver = xr.open_dataarray(INDICATORPATH / fname)

            # Day of Ripeness
            fname = f"pinotnoir_ripeness_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                rip = ripeness(
                    climDS,
                    scen,
                    "tas",
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")} if climDS.res == "5km" else None,
                )
                write_netcdf(rip, INDICATORPATH / fname, progressbar=True, verbose=True)
            rip = xr.open_dataarray(INDICATORPATH / fname)

            # CLIMATE INDICATORS
            # Chilling Hours
            fname = f"0ch7_0601-0831_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                ch, loop = chilling_hours(
                    # climdata decorator params
                    climDS,
                    scen,
                    ["tasmin", "tasmax"],
                    freq="YS-JUN",
                    offset={"months": 1},
                    chunks={"time": xr.groupers.TimeResampler("YS-JUN")},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(ch, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(ch)

            # Frost Survival from Budbreak to 31 Dec
            fname = f"pinotnoir_frost-survival_budbreak-veraison_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                fs, loop = frost_survival(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tasmin",
                    dbb=dbb,
                    veraison=ver,
                    units="",
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(fs, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(fs)

            # Heat Survival from Veraison to Ripeness
            fname = f"pinotnoir_heat-survival_veraison-ripeness_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                hs, loop = heat_survival(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tasmax",
                    veraison=ver,
                    ripeness=rip,
                    units="",
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(hs, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(hs)

            # Total Precipitation Mar-Apr
            fname = f"prcptot_0301-0430_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                prcptot_ds = prcptot(
                    climDS, scen, "pr", units="mm", chunks={"time": xr.groupers.TimeResampler("YS-JUL")}
                )
                write_netcdf(prcptot_ds, INDICATORPATH / fname, progressbar=True, verbose=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compute and save all Pinot noir climate indicators.")
    parser.add_argument("--res", nargs="+", default=["5km", "1km"], help="Resolution(s) to process (e.g. 5km, 1km)")
    args = parser.parse_args()
    compute(args.res)

"""Kiwifruit suitability climate indicators."""

import argparse

import lsapy.standardize as lstd
import numpy as np
import xarray as xr
import xclim
from xclim.core.calendar import select_time
from xclim.indicators import atmos

from nzlusdb.core import indicators
from nzlusdb.core.climdataset import climateDS, climdata
from nzlusdb.suitability.indicators import INDICATORPATH, LoopOverYearsWithPath
from nzlusdb.utils import downweight_season, write_netcdf

xclim.set_options(as_dataset=False)


# Define indicators
@climdata
def day_budbreak(data):
    """Day of budbreak."""
    return indicators.day_budbreak(data, freq="YS-MAY")


@climdata
def tg_mean(data):
    """Mean annual temperature between May 1 and Jul 31."""
    return atmos.tg_mean(data, freq="YS-MAY", date_bounds=("05-01", "07-31"))


@climdata
def growing_degree_days(data):
    """Growing degree days between Oct 1 and Apr 30."""
    return atmos.growing_degree_days(data, thresh="10 degC", freq="YS-JUL", date_bounds=("10-01", "04-30"))


@climdata
def frost_survival(data, dbb, tmp_files=True, year_break=None):
    """Frost survival during growing period (Aug 13 to Jun 30)."""

    def _downweight(data, start, end):
        weights = select_time(xr.where(data.notnull(), 1, np.nan), doy_bounds=(224, 181)).astype("float32")
        weights = weights.rename("weight")
        weights = xr.where(weights.time.dt.dayofyear == 74, 0.5, weights)  # noqa: PLR2004
        weights = downweight_season(
            weights,
            "doy_bounds",
            {"start": (start, end), "end": (74, 181)},
            values=0,
            interp_method="linear",
        )
        return weights

    def _yearly_fsg(data, dbb):
        weights = _downweight(data, 225, dbb)
        return indicators.frost_survival(
            data,
            weights,
            func=lstd.vetharaniam2022_eq3,
            fparams={"a": 1, "b": -2},
            freq="YS-JUL",
            doy_bounds=(225, 181),
        )

    loop = LoopOverYearsWithPath(data, _yearly_fsg, freq="YS-JUL", filename="tmp_kiwifruit_frost_survival_<YEAR>.nc")
    fsg = loop(dbb=dbb, varname="frost_survival", tmp_files=tmp_files, year_break=year_break)
    return fsg, loop


@climdata
def tn_min(data):
    """Minimum annual temperature."""
    data = data.sel(time=slice("1960-07-01", "1963-06-30"))
    return atmos.tn_min(data, freq="YS-JUL")


def compute(resolution="5km"):
    """Compute and save all kiwifruit climate indicators."""
    if isinstance(resolution, str):
        resolution = [resolution]

    for res in resolution:
        climDS = climateDS[f"nzlusdb_{res}"]

        for scen in climDS.scenario:
            # Day of budbreak
            fname = f"kiwifruit_day_budbreak_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                dbb = day_budbreak(
                    climDS,
                    scen,
                    "tas",
                    units="",
                    freq="YS-MAY",
                    offset={"months": 2},
                    chunks={"time": xr.groupers.TimeResampler("YS-MAY")},
                )
                write_netcdf(dbb, INDICATORPATH / fname, progressbar=True, verbose=True)
            dbb = xr.open_dataarray(INDICATORPATH / fname)

            # Mean Temperature
            fname = f"tgm_0501-0731_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                tgm = tg_mean(
                    climDS,
                    scen,
                    "tas",
                    units="degC",
                    freq="YS-MAY",
                    offset={"months": 2},
                    chunks={"time": xr.groupers.TimeResampler("YS-MAY")},
                )
                write_netcdf(tgm, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Growing Degree Days
            fname = f"gdd10_1001-0430_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                gdd = growing_degree_days(
                    climDS, scen, "tas", units="degC d", chunks={"time": xr.groupers.TimeResampler("YS-JUL")}
                )
                write_netcdf(gdd, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Frost Survival during Growth
            fname = f"kiwifruit_frost_survival_225-181_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                fsg, loop = frost_survival(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tasmin",
                    dbb=dbb,
                    units="",
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(fsg, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(fsg)

            # Minimum Temperature
            fname = f"tnn_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                tnm = tn_min(climDS, scen, "tasmin", units="degC", chunks={"time": xr.groupers.TimeResampler("YS-JUL")})
                write_netcdf(tnm, INDICATORPATH / fname, progressbar=True, verbose=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compute and save all kiwifruit climate indicators.")
    parser.add_argument("--res", nargs="+", default=["5km", "1km"], help="Resolution(s) to process (e.g. 5km, 1km)")
    args = parser.parse_args()
    compute(args.res)

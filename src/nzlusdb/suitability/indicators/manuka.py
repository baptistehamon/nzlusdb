"""Manuka suitability climate indicators."""

import argparse

import xarray as xr
import xclim
from xclim.indicators import atmos

from nzlusdb.core.climdataset import climateDS, climdata
from nzlusdb.suitability.indicators import INDICATORPATH
from nzlusdb.utils import write_netcdf

xclim.set_options(as_dataset=False)


# Define indicators
@climdata
def tx_mean(data):
    """Mean maximum temperature between Oct 15 and Jan 31."""
    data = data.sel(time=slice("1960-07-01", "1962-06-30"))
    return atmos.tx_mean(data, freq="YS-JUL", date_bounds=("10-15", "01-31"))


@climdata
def tn_mean(data):
    """Mean minimum temperature between Jun 22 and Sep 22."""
    data = data.sel(time=slice("1960-06-01", "1962-05-31"))
    return atmos.tn_mean(data, freq="YS-JUN", date_bounds=("06-22", "09-22"))


def compute(resolution="5km"):
    """Compute and save all manuka climate indicators."""
    if isinstance(resolution, str):
        resolution = [resolution]

    for res in resolution:
        climDS = climateDS[f"nzlusdb_{res}"]

        for scen in climDS.scenario:
            # Mean Max Temperature
            fname = f"txm_1015-0131_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                txm = tx_mean(
                    climDS, scen, "tasmax", units="degC", chunks={"time": xr.groupers.TimeResampler("YS-JUL")}
                )
                write_netcdf(txm, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Mean Min Temperature
            fname = f"tnm_0622-0922_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                tnm = tn_mean(
                    climDS,
                    scen,
                    "tasmin",
                    units="degC",
                    freq="YS-JUN",
                    offset={"months": 1},
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")},
                )
                write_netcdf(tnm, INDICATORPATH / fname, progressbar=True, verbose=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compute and save all manuka climate indicators.")
    parser.add_argument("--res", nargs="+", default=["5km", "1km"], help="Resolution(s) to process (e.g. 5km, 1km)")
    args = parser.parse_args()
    compute(args.res)

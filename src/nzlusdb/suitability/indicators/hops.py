"""Hops suitability climate indicators."""

import argparse

import xarray as xr
import xclim
from xclim.compute.generic import count_occurrences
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
def prcptot(data):
    """Total annual precipitation."""
    return atmos.precip_accumulation(data, freq="YS-JUL")


@climdata
def chilling_hours(data, tmp_files=True, year_break=None):
    """Chilling hours between May 1 and Aug 31."""

    def _yearly_chilling_hours(data):
        # keep only relevant time period to compute hourly temperature
        data = select_time(data, date_bounds=("05-01", "08-31"), drop=True)
        tas = make_hourly_temperature(data["tasmin"], data["tasmax"]).astype("float32")
        return indicators.chilling_hours(tas, high="7 degC", date_bounds=("05-01", "08-31"), freq="YS-MAY").astype(
            "float32"
        )

    # rename lat/lon if needed for 5km data
    data = data.rename({"latitude": "lat", "longitude": "lon"}) if "latitude" in data.coords else data

    loop = LoopOverYearsWithPath(
        data, _yearly_chilling_hours, freq="YS-MAY", filename="tmp_hops_chilling_hours_<YEAR>.nc"
    )
    ch = loop("chilling_hours", tmp_files=tmp_files, year_break=year_break)
    return ch, loop


@climdata
def tn_mean(data):
    """Mean minimum temperature between Aug 15 and Oct 15."""
    return atmos.tn_mean(data, freq="YS-JUL", date_bounds=("08-15", "10-15"))


@climdata
def tg_mean(data):
    """Mean temperature between Dec 1 and Jan 31."""
    return atmos.tg_mean(data, freq="YS-JUL", date_bounds=("12-01", "01-31"))


@climdata
def tx_mean(data):
    """Mean maximum temperature between Feb 1 and Mar 15."""
    return atmos.tx_mean(data, freq="YS-JUL", date_bounds=("02-01", "03-15"))


@climdata
def year_with_hot_week(data, tmp_files=True, year_break=None):
    """Number of years with at least one hot week (3 days over 35C in a 7-day period) between Mar 1 and Apr 20."""

    def _yearly_yhw(data):
        return indicators.hot_weeks(
            data, thresh="35 degC", period_thresh="2 days", freq="YS-JUL", date_bounds=("03-01", "04-20")
        ).astype("float32")

    loop = LoopOverYearsWithPath(data, _yearly_yhw, freq="YS-JUL", filename="tmp_hops_hot-week_<YEAR>.nc")
    yhw = loop("hot_weeks", tmp_files=tmp_files, year_break=year_break)
    yhw = count_occurrences(yhw, condition=">", thresh="0 years", freq="YS-JUL").rename("years_with_hot_week")
    yhw = yhw.where(data.isel(time=0).notnull()).astype("float32")
    return yhw, loop


def compute(resolution="5km"):  # noqa: PLR0915
    """Compute and save all hops climate indicators."""
    if isinstance(resolution, str):
        resolution = [resolution]

    for res in resolution:
        climDS = climateDS[f"nzlusdb_{res}"]

        for scen in climDS.scenario:
            # Total Precip
            fname = f"prcptot_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                prcptot_ds = prcptot(
                    climDS, scen, "pr", units="mm", chunks={"time": xr.groupers.TimeResampler("YS-JUL")}
                )
                write_netcdf(prcptot_ds, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Chilling Hours
            fname = f"ch7_0501-0831_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                ch, loop = chilling_hours(
                    # climdata decorator params
                    climDS,
                    scen,
                    ["tasmin", "tasmax"],
                    freq="YS-MAY",
                    offset={"months": 2},
                    chunks={"time": xr.groupers.TimeResampler("YS-MAY")},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(ch, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(ch)

            # Mean Min Temperature
            fname = f"tnm_0815-1015_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                tnm = tn_mean(
                    climDS, scen, "tasmin", units="degC", chunks={"time": xr.groupers.TimeResampler("YS-JUL")}
                )
                write_netcdf(tnm, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Mean Temperature
            fname = f"tgm_1201-0131_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                tgm = tg_mean(climDS, scen, "tas", units="degC", chunks={"time": xr.groupers.TimeResampler("YS-JUL")})
                write_netcdf(tgm, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Mean Max Temperature
            fname = f"txm_0201-0315_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                txm = tx_mean(
                    climDS, scen, "tasmax", units="degC", chunks={"time": xr.groupers.TimeResampler("YS-JUL")}
                )
                write_netcdf(txm, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Years with Hot Week
            fname = f"years-7days-3txge35_0301-0420_10yr_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                yhw, loop = year_with_hot_week(
                    climDS,
                    scen,
                    "tasmax",
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )

                # workaround to handle historical and projection transition for rolling sum
                if scen == "historical":
                    yhw.to_netcdf(INDICATORPATH / "tmp_hops_hot-week_hist.nc")
                else:
                    hist = xr.open_dataarray(INDICATORPATH / "tmp_hops_hot-week_hist.nc")
                    hist = hist.isel(time=slice(-9, None))  # get last 9 years of hist data for rolling sum
                    projtime = yhw.time.values
                    yhw = xr.concat([hist, yhw], dim="time")
                yhw = yhw.chunk({"time": -1}).rolling(time=10).sum()  # 10-yr rolling sum
                if scen != "historical":
                    yhw = yhw.sel(time=projtime)
                write_netcdf(yhw, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(yhw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compute and save all hops climate indicators.")
    parser.add_argument("--res", nargs="+", default=["5km", "1km"], help="Resolution(s) to process (e.g. 5km, 1km)")
    args = parser.parse_args()
    compute(args.res)

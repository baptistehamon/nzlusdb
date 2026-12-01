"""Cherry suitability climate indicators."""

import argparse

import lsapy.standardize as lstd
import numpy as np
import xarray as xr
import xclim
from xclim.compute.generic import day_threshold_reached
from xclim.compute.helpers import make_hourly_temperature
from xclim.core.calendar import doy_to_days_since, select_time
from xclim.indicators import atmos

import nzlusdb.core.indcompute as idc
from nzlusdb.core import indicators
from nzlusdb.core.climdataset import climateDS, climdata, open_climdata_timeserie
from nzlusdb.suitability.indicators import INDICATORPATH, LoopOverYearsWithPath
from nzlusdb.utils import write_netcdf

xclim.set_options(as_dataset=False)


# Define indicators
@climdata
def daily_cumulative_difference(data, weights=None, bypass=False, tmp_files=True, year_break=None):
    """Annual cumulative sum of daily temperature difference above 4.5 degC."""

    def _yearly_cumdiff(data):
        out = idc.cumulative_difference(
            data, thresh="4.5 degC", condition=">", freq="YS-JUL", date_bounds=("07-15", "04-30")
        )
        return out.where(data.notnull())

    data *= weights if weights is not None else 1
    loop = LoopOverYearsWithPath(data, _yearly_cumdiff, freq="YS-JUL", filename="tmp_cherry_cumdiff4.5_<YEAR>.nc")
    cumdiff = loop("tas", tmp_files=tmp_files, year_break=year_break) if not bypass else _yearly_cumdiff(data)
    return cumdiff, loop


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
def growing_degree_days_dbb(data, dbb, tmp_files=True, year_break=None):
    """Growing degree days between day of budbreak and Apr 30."""

    def _yearly_gdd_dbb(data, dbb):
        return atmos.growing_degree_days(data, thresh="4.5 degC", freq="YS-JUL", doy_bounds=(dbb, 120))

    loop = LoopOverYearsWithPath(data, _yearly_gdd_dbb, freq="YS-JUL", filename="tmp_cherry_gdd_dbb_<YEAR>.nc")
    gdd_dbb = loop(dbb=dbb, varname="growing_degree_days", tmp_files=tmp_files, year_break=year_break)
    return gdd_dbb, loop


@climdata
def frost_survival(data, weight, tmp_files=True, year_break=None):
    """Frost survival during growing period (from open cluster to ripening)."""

    def _yearly_fsg(data, weight):
        return indicators.frost_survival(
            data, weight, func=lstd.logistic, fparams={"a": 1.099, "b": -3.4}, freq="YS-JUL"
        )

    loop = LoopOverYearsWithPath(data, _yearly_fsg, freq="YS-JUL", filename="tmp_cherry_frost_survival_<YEAR>.nc")
    fsg = loop(weight=weight, varname="frost_survival", tmp_files=tmp_files, year_break=year_break)
    return fsg, loop


def budbreak_to_31dec(day_budbreak):
    """Days from budbreak to 31 Dec."""
    days_31dec = doy_to_days_since(xr.full_like(day_budbreak, 365), "07-01").astype("float32")
    days_budbreak = doy_to_days_since(day_budbreak, "07-01").astype("float32")
    out = (days_31dec - days_budbreak).clip(min=0).rename("days_budbreak_to_31dec").assign_attrs(units="days")
    return xr.apply_ufunc(
        lstd.logistic,
        out,
        kwargs={"a": 0.2478, "b": 77},
        dask="parallelized",
    ).convert_calendar("standard")


def frost_cold(frost_survival, days_budbreak_to_31dec):
    """Frost and cold indicator as the product of frost survival and days from budbreak to 31 Dec."""
    with xr.set_options(keep_attrs=False):
        out = (frost_survival * days_budbreak_to_31dec).rename("frost_cold")
    return out.assign_attrs(
        units="1",
        long_name="Frost and cold",
        description="Frost and cold indicator as the product of frost survival and days from budbreak to 31 Dec.",
    )


@climdata
def cracking_survival(data, weight, res):
    """Cracking survival from Nov 1 to ripening."""
    data = data.chunk({"realization": 3})
    if res == "25km":
        return indicators.cracking_survival(
            data,
            weight,
            func=lstd.logistic,
            fparams={"a": -0.1108, "b": 109.9},
            freq="YS-JUL",
            date_bounds=("11-01", "06-30"),
        )

    if res == "5km":
        # loop over years to avoid memory issues
        years = np.unique(data.time.dt.year.values)
        out = []
        for y in years[:-1]:
            data_yr = data.sel(time=slice(f"{y}-07-01", f"{y + 1}-06-30"))
            weight_yr = weight.sel(time=slice(f"{y}-07-01", f"{y + 1}-06-30"))
            ss = indicators.cracking_survival(
                data_yr,
                weight_yr,
                func=lstd.logistic,
                fparams={"a": -0.1108, "b": 109.9},
                freq="YS-JUL",
                date_bounds=("11-01", "06-30"),
            )
            fname = INDICATORPATH / f"tmp_craking_survival_{y}_5km.nc"
            write_netcdf(ss, fname, progressbar=True, verbose=False)
            out.append(fname)

        fp = out
        out = xr.open_mfdataset(out, combine="by_coords").load()["cracking_survival"]
        for f in fp:
            f.unlink()
        return out


def compute(resolution="5km"):  # noqa: PLR0912, PLR0914, PLR0915
    """Compute and save all cherry climate indicators."""
    if isinstance(resolution, str):
        resolution = [resolution]

    for res in resolution:
        climDS = climateDS[f"nzlusdb_{res}"]

        for scen in climDS.scenario:
            period = open_climdata_timeserie(
                climDS, scen, ["tas", "tasmax", "tasmin", "hurs"], ens_kwargs={"calendar": "noleap"}
            )

            # PHENOLOGY
            # Cumulative Difference Sum above 4.5 degC
            fname = f"cherry_cumdiff4.5_daily_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                chunks = {"time": xr.groupers.TimeResampler("YS-JUL")} if climDS.res == "5km" else {}
                cumdiff, loop = daily_cumulative_difference(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    units="degC d",
                    chunks=chunks,
                    is_loop=True,
                    convert_calendar=False,
                    # LoopOverYears params
                    bypass=climDS.res == "25km",
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(cumdiff, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(cumdiff)
            cumdiff = xr.open_dataarray(INDICATORPATH / fname)

            # Budbreak Probability
            fname = f"cherry_budbreak-probability_daily_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                dbb_prob = (
                    xr.apply_ufunc(
                        lstd.logistic,
                        cumdiff.chunk({"latitude": 130, "realization": 1} if climDS.res == "5km" else {}),
                        kwargs={"a": 0.1446, "b": 174},
                        dask="parallelized",
                    )
                    .rename("budbreak_probability")
                    .assign_attrs(units="1")
                )
                write_netcdf(dbb_prob, INDICATORPATH / fname, progressbar=True, verbose=True)
            dbb_prob = xr.open_dataarray(INDICATORPATH / fname)

            # Day of Budbreak
            fname = f"cherry_day_budbreak_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                dbb = (
                    day_threshold_reached(
                        dbb_prob.chunk({"latitude": 130, "realization": 1} if climDS.res == "5km" else {}),
                        condition=">=",
                        thresh="0.5",
                        freq="YS-JUL",
                    )
                    .rename("day_budbreak")
                    .astype("float32")
                )
                write_netcdf(dbb, INDICATORPATH / fname, progressbar=True, verbose=True)
            dbb = xr.open_dataarray(INDICATORPATH / fname)

            # Open-cluster Probability
            fname = f"cherry_open-cluster-probability_daily_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                oc_prob = (
                    xr.apply_ufunc(
                        lstd.logistic,
                        cumdiff.chunk({"latitude": 130, "realization": 1} if climDS.res == "5km" else {}),
                        kwargs={"a": 0.1156, "b": 211},
                        dask="parallelized",
                    )
                    .rename("open_cluster_probability")
                    .assign_attrs(units="1")
                )
                write_netcdf(oc_prob, INDICATORPATH / fname, progressbar=True, verbose=True)
            oc_prob = xr.open_dataarray(INDICATORPATH / fname)

            # Ripening Probability
            fname = f"cherry_ripening-probability_daily_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                # compute weighted cumulative difference above 4.5 degC using open-cluster probability as weights
                wght_cumdiff, loop = daily_cumulative_difference(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    weights=dbb_prob,
                    units="degC d",
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")} if climDS.res == "5km" else {},
                    is_loop=True,
                    convert_calendar=False,
                    # LoopOverYears params
                    bypass=climDS.res == "25km",
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(
                    wght_cumdiff, INDICATORPATH / "tmp_weighted-diffcumsum4.5.nc", progressbar=True, verbose=False
                )
                loop.cleanup(wght_cumdiff)
                wght_cumdiff = xr.open_dataarray(INDICATORPATH / "tmp_weighted-diffcumsum4.5.nc")

                # compute ripening probability using weighted cumulative difference as input
                ripening_prob = (
                    xr.apply_ufunc(
                        lstd.vetharaniam2022_eq5,
                        wght_cumdiff.chunk({"latitude": 130, "realization": 1} if climDS.res == "5km" else {}),
                        kwargs={"a": -0.8482, "b": 839.1},
                        dask="parallelized",
                        output_dtypes="float32",
                    )
                    .rename("ripening_probability")
                    .assign_attrs(units="1")
                )
                write_netcdf(ripening_prob, INDICATORPATH / fname, progressbar=True, verbose=True)
            ripening_prob = xr.open_dataarray(INDICATORPATH / fname)

            # Open-cluster to Ripening Probability
            fname = f"cherry_oc-to-ripening-probability_daily_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                chunks = {"latitude": 130, "realization": 1} if climDS.res == "5km" else {}
                oc_to_ripening_prob = (
                    (oc_prob.chunk(chunks) * (1 - ripening_prob.chunk(chunks)))
                    .rename("open_cluster_to_ripening_probability")
                    .assign_attrs(units="1")
                )
                write_netcdf(oc_to_ripening_prob, INDICATORPATH / fname, progressbar=True, verbose=True)
            oc_to_ripening_prob = xr.open_dataarray(INDICATORPATH / fname)

            # CLIMATE INDICATORS
            # Chilling Hours
            fname = f"ch7_0601-0831_annual_{scen}_{climDS.res}.nc"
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

            # Growing Degree Days from Day of Budbreak
            fname = f"cherry_gdd4.5_dbb-0430_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                gdd_dbb, loop = growing_degree_days_dbb(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    dbb=dbb,
                    units="degC d",
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(gdd_dbb, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(gdd_dbb)

            # Frost Survival during Growth
            fname = f"cherry_frost-survival_opencluster-ripening_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                fsg, loop = frost_survival(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tasmin",
                    weight=oc_to_ripening_prob.chunk(
                        {"time": xr.groupers.TimeResampler("YS-JUL")} if climDS.res == "5km" else {}
                    ),
                    chunks={"time": xr.groupers.TimeResampler("YS-JUL")},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(fsg, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(fsg)
            fsg = xr.open_dataarray(INDICATORPATH / fname)

            # Time from Budbreak to 31 Dec
            fname = f"cherry_days-budbreak-to-31dec_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                dbb_to_31dec = budbreak_to_31dec(dbb)
                write_netcdf(dbb_to_31dec, INDICATORPATH / fname, progressbar=True, verbose=True)
            dbb_to_31dec = xr.open_dataarray(INDICATORPATH / fname)

            # Frost and Cold
            fname = f"cherry_frost-cold_opencluster-ripening_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                fc = frost_cold(fsg, dbb_to_31dec)
                write_netcdf(fc, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Craking Survival
            fname = f"cherry_cracking-survival_1101-ripening_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                cs = cracking_survival(
                    climDS, "hurs", weight=(1 - ripening_prob), period=period, units="", res=climDS.res
                )
                write_netcdf(cs, INDICATORPATH / fname, progressbar=True, verbose=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compute and save all cherry climate indicators.")
    parser.add_argument("--res", nargs="+", default=["5km", "1km"], help="Resolution(s) to process (e.g. 5km, 1km)")
    args = parser.parse_args()
    compute(args.res)

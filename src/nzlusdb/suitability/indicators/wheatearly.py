"""Early wheat suitability climate indicators."""

import argparse

import numpy as np
import pynar as pn
import xarray as xr
import xclim
from xclim.core.calendar import days_since_to_doy, doy_to_days_since
from xclim.indicators import atmos

from nzlusdb.core.climdataset import climateDS, climdata
from nzlusdb.suitability.indicators import INDICATORPATH, LoopOverYearsWithPath
from nzlusdb.utils import write_netcdf

xclim.set_options(as_dataset=False)

# Define phenology parameters for wheat
PHENO_PARAMS = {
    "sensiphot": 0,
    "phobase": 6.3,
    "phosat": 20,
    "optimum_temp": 6.5,
    "thermal_sensi": 10,
    "vern_mindays": 7,
    "vern_ndays": 35,
    "tmin_thresh": 0,
    "tmax_thresh": 25,
    "tstop_thresh": 100,
}


# Define indicators
def _rename_latlon(data):
    """Rename latitude and longitude dimensions to lat and lon."""
    # rename dims for 1km climate data because lat dim used
    # to compute day length as part of phenological stage computation
    return data.rename({"latitude": "lat", "longitude": "lon"}) if "latitude" in data.coords else data


@climdata
def emergence(data, tmp_files=True, year_break=None):
    """Day of crop emergence."""

    def _compute_emergence(data):
        return pn.phenological_stage(
            data,
            thresh=120,
            params=PHENO_PARAMS,
            cycle_start="04-15",
            freq="YS-APR",
        ).astype("float32")

    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _compute_emergence, freq="YS-APR", filename="tmp_wheatearly_emergence_<YEAR>.nc")
    s1 = loop("dayofyear", tmp_files=tmp_files, year_break=year_break)
    return s1, loop


@climdata
def ear_1cm(data, s1, tmp_files=True, year_break=None):
    """Day of ear 1cm."""

    def _compute_ear_1cm(data, s1):
        return pn.phenological_stage(
            data,
            thresh=210,
            params=PHENO_PARAMS,
            is_photoperiod=True,
            is_vernalisation=True,
            cycle_start="04-15",
            start_from=s1,
            freq="YS-APR",
        ).astype("float32")

    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _compute_ear_1cm, freq="YS-APR", filename="tmp_wheatearly_ear-1cm_<YEAR>.nc")
    s2 = loop(s1=s1, varname="dayofyear", tmp_files=tmp_files, year_break=year_break)
    return s2, loop


@climdata
def flag_leaf(data, s2, tmp_files=True, year_break=None):
    """Day of flag leaf."""

    def _compute_flag_leaf(data, s2):
        return pn.phenological_stage(
            data,
            thresh=260,
            params=PHENO_PARAMS,
            is_photoperiod=True,
            is_vernalisation=True,
            cycle_start="04-15",
            start_from=s2,
            freq="YS-APR",
        ).astype("float32")

    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _compute_flag_leaf, freq="YS-APR", filename="tmp_wheatearly_flag-leaf_<YEAR>.nc")
    s3 = loop(s2=s2, varname="dayofyear", tmp_files=tmp_files, year_break=year_break)
    return s3, loop


@climdata
def anthesis(data, s3, tmp_files=True, year_break=None):
    """Day of anthesis."""

    def _compute_anthesis(data, s3):
        return pn.phenological_stage(
            data,
            thresh=245,
            params=PHENO_PARAMS,
            is_photoperiod=True,
            is_vernalisation=True,
            cycle_start="04-15",
            start_from=s3,
            freq="YS-APR",
        ).astype("float32")

    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _compute_anthesis, freq="YS-APR", filename="tmp_wheatearly_anthesis_<YEAR>.nc")
    s4 = loop(s3=s3, varname="dayofyear", tmp_files=tmp_files, year_break=year_break)
    return s4, loop


@climdata
def maturity(data, s4, tmp_files=True, year_break=None):
    """Day of maturity."""

    def _fill_missing_maturity(data, s5):
        """Fill missing maturity values with a specified value where climate data exists."""
        return xr.where(
            s5.notnull(),
            s5,
            xr.where(data.isel(time=0).notnull(), 90, np.nan),
            keep_attrs=True,
        ).astype(s5.dtype)

    def _compute_maturity(data, s4):
        return pn.phenological_stage(
            data,
            thresh=700,
            params=PHENO_PARAMS,
            cycle_start="04-15",
            start_from=s4,
            freq="YS-APR",
        ).astype("float32")

    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _compute_maturity, freq="YS-APR", filename="tmp_wheatearly_maturity_<YEAR>.nc")
    s5 = loop(s4=s4, varname="dayofyear", tmp_files=tmp_files, year_break=year_break)
    s5 = _fill_missing_maturity(data, s5)
    return s5, loop


# Define indicators
@climdata
def prcptot(data):
    """Total annual precipitation."""
    return atmos.precip_accumulation(data, freq="YS-JUL")


@climdata
def winter_frost_days(data, s1, s2, tmp_files=True, year_break=None):
    """Number of days below -8°C between crop emergence and ear 1cm."""

    def _yearly_wfd(data, s1, s2):
        return atmos.frost_days(data, thresh="-8 degC", freq="YS-APR", doy_bounds=(s1, s2)).astype("float32")

    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _yearly_wfd, freq="YS-APR", filename="tmp_wheatearly_fdm8_<YEAR>.nc")
    fdm8 = loop(s1=s1, s2=s2, varname="frost_days", tmp_files=tmp_files, year_break=year_break)
    return fdm8, loop


@climdata
def growth_frost_days(data, s2, s3, tmp_files=True, year_break=None):
    """Number of days below -5°C between ear 1cm and flag leaf."""

    def _yearly_gfd(data, s2, s3):
        return atmos.frost_days(data, thresh="-5 degC", freq="YS-APR", doy_bounds=(s2, s3)).astype("float32")

    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _yearly_gfd, freq="YS-APR", filename="tmp_wheatearly_fdm5_<YEAR>.nc")
    fdm5 = loop(s2=s2, s3=s3, varname="frost_days", tmp_files=tmp_files, year_break=year_break)
    return fdm5, loop


@climdata
def flowering_heat_days(data, s4, tmp_files=True, year_break=None):
    """Number of days above 30°C between anthesis +/- 30 days."""

    def _yearly_fhd(data, s4):
        start = days_since_to_doy(doy_to_days_since(s4) - 30)
        end = days_since_to_doy(doy_to_days_since(s4) + 30)
        return atmos.hot_days(data, doy_bounds=(start, end), thresh="30 degC", freq="YS-APR").astype("float32")

    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(
        data, _yearly_fhd, freq="YS-APR", filename="tmp_wheatearly_flowering_heat_days_<YEAR>.nc"
    )
    txge30 = loop(s4=s4, varname="hot_days", tmp_files=tmp_files, year_break=year_break)
    return txge30, loop


def compute(resolution="5km"):  # noqa: PLR0912, PLR0914, PLR0915
    """Compute and save all early wheat climate indicators."""
    if isinstance(resolution, str):
        resolution = [resolution]

    for res in resolution:
        climDS = climateDS[f"nzlusdb_{res}"]

        for scen in climDS.scenario:
            # PHENOLOGY
            # Emergence
            fname = f"wheatearly_emergence_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                s1, loop = emergence(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    freq="YS-APR",
                    chunks={"time": xr.groupers.TimeResampler("YS-APR")} if climDS.res == "5km" else {},
                    convert_calendar=False,
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(s1, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(s1)
            s1 = xr.open_dataarray(INDICATORPATH / fname)

            # Ear 1cm
            fname = f"wheatearly_ear-1cm_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                s2, loop = ear_1cm(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    # start accumulation the day after emergence
                    s1=days_since_to_doy(doy_to_days_since(s1) + 1),
                    freq="YS-APR",
                    chunks={"time": xr.groupers.TimeResampler("YS-APR")} if climDS.res == "5km" else {},
                    convert_calendar=False,
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(s2, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(s2)
            s2 = xr.open_dataarray(INDICATORPATH / fname)

            # Flag Leaf
            fname = f"wheatearly_flag-leaf_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                s3, loop = flag_leaf(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    s2=days_since_to_doy(doy_to_days_since(s2) + 1),
                    freq="YS-APR",
                    chunks={"time": xr.groupers.TimeResampler("YS-APR")} if climDS.res == "5km" else {},
                    convert_calendar=False,
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(s3, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(s3)
            s3 = xr.open_dataarray(INDICATORPATH / fname)

            # Anthesis
            fname = f"wheatearly_anthesis_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                s4, loop = anthesis(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    s3=days_since_to_doy(doy_to_days_since(s3) + 1),
                    freq="YS-APR",
                    chunks={"time": xr.groupers.TimeResampler("YS-APR")} if climDS.res == "5km" else {},
                    convert_calendar=False,
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(s4, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(s4)
            s4 = xr.open_dataarray(INDICATORPATH / fname)

            # Maturity
            fname = f"wheatearly_maturity_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                s5, loop = maturity(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    s4=days_since_to_doy(doy_to_days_since(s4) + 1),
                    freq="YS-APR",
                    chunks={"time": xr.groupers.TimeResampler("YS-APR")} if climDS.res == "5km" else {},
                    convert_calendar=False,
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(s5, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(s5)
            s5 = xr.open_dataarray(INDICATORPATH / fname)

            # CLIMATE INDICATORS
            # # Total Precipitation
            fname = f"prcptot_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                prcptot_ds = prcptot(
                    climDS, scen, "pr", units="mm", chunks={"time": xr.groupers.TimeResampler("YS-JUL")}
                )
                write_netcdf(prcptot_ds, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Winter Frost Days
            fname = f"wheatearly_fdm8_emergence-ear1cm_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                fdm8, loop = winter_frost_days(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tasmin",
                    s1=s1,
                    s2=s2,
                    freq="YS-APR",
                    chunks={"time": xr.groupers.TimeResampler("YS-APR")} if climDS.res == "5km" else {},
                    offset={"months": 3},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(fdm8, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(fdm8)

            # Growth Frost Days
            fname = f"wheatearly_fdm5_ear1cm-flagleaf_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                fdm5, loop = growth_frost_days(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tasmin",
                    s2=s2,
                    s3=s3,
                    freq="YS-APR",
                    chunks={"time": xr.groupers.TimeResampler("YS-APR")} if climDS.res == "5km" else {},
                    offset={"months": 3},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(fdm5, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(fdm5)

            # Flowering Heat Days
            fname = f"wheatearly_txge30_30anthesis-anthesis30_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                txge30, loop = flowering_heat_days(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tasmax",
                    s4=s4,
                    freq="YS-APR",
                    chunks={"time": xr.groupers.TimeResampler("YS-APR")} if climDS.res == "5km" else {},
                    offset={"months": 3},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(txge30, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(txge30)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compute and save all early wheat climate indicators.")
    parser.add_argument("--res", nargs="+", default=["5km", "1km"], help="Resolution(s) to process (e.g. 5km, 1km)")
    args = parser.parse_args()
    compute(args.res)

"""Late maize (volga) suitability climate indicators."""

import argparse

import numpy as np
import pynar as pn
import xarray as xr
import xclim
from xclim.core.calendar import days_since_to_doy, doy_to_days_since
from xclim.indicators import atmos

from nzlusdb.core import indicators
from nzlusdb.core.climdataset import climateDS, climdata
from nzlusdb.suitability.indicators import INDICATORPATH, LoopOverYearsWithPath
from nzlusdb.utils import write_netcdf

xclim.set_options(as_dataset=False)

# Define phenology parameters for maize
PHENO_PARAMS = {
    "tmin_thresh": 6,
    "tmax_thresh": 30,
    "tstop_thresh": 40,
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
            thresh=80,
            params=PHENO_PARAMS,
            cycle_start="11-01",
            freq="YS-NOV",
        ).astype("float32")

    data = data.sel(time=slice("1960-11-01", "1963-10-31"))
    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _compute_emergence, freq="YS-NOV", filename="tmp_maizeearly_emergence_<YEAR>.nc")
    s1 = loop("dayofyear", tmp_files=tmp_files, year_break=year_break)
    return s1, loop


@climdata
def stem_elongation(data, s1, tmp_files=True, year_break=None):
    """Day of beginning of stem elongation."""

    def _compute_stem_elongation(data, s1):
        return pn.phenological_stage(
            data,
            thresh=288,
            params=PHENO_PARAMS,
            cycle_start="11-01",
            start_from=s1,
            freq="YS-NOV",
        ).astype("float32")

    data = data.sel(time=slice("1960-11-01", "1963-10-31"))
    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(
        data, _compute_stem_elongation, freq="YS-NOV", filename="tmp_maizeearly_stem-elongation_<YEAR>.nc"
    )
    s2 = loop(s1=s1, varname="dayofyear", tmp_files=tmp_files, year_break=year_break)
    return s2, loop


@climdata
def meiosis(data, s2, tmp_files=True, year_break=None):
    """Day of meiosis."""

    def _compute_meiosis(data, s2):
        return pn.phenological_stage(
            data,
            thresh=120,
            params=PHENO_PARAMS,
            cycle_start="11-01",
            start_from=s2,
            freq="YS-NOV",
        ).astype("float32")

    data = data.sel(time=slice("1960-11-01", "1963-10-31"))
    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _compute_meiosis, freq="YS-NOV", filename="tmp_maizeearly_meiosis_<YEAR>.nc")
    s3 = loop(s2=s2, varname="dayofyear", tmp_files=tmp_files, year_break=year_break)
    return s3, loop


@climdata
def anthesis(data, s3, tmp_files=True, year_break=None):
    """Day of anthesis."""

    def _compute_anthesis(data, s3):
        return pn.phenological_stage(
            data,
            thresh=527,
            params=PHENO_PARAMS,
            cycle_start="11-01",
            start_from=s3,
            freq="YS-NOV",
        ).astype("float32")

    data = data.sel(time=slice("1960-11-01", "1963-10-31"))
    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _compute_anthesis, freq="YS-NOV", filename="tmp_maizeearly_anthesis_<YEAR>.nc")
    s4 = loop(s3=s3, varname="dayofyear", tmp_files=tmp_files, year_break=year_break)
    return s4, loop


@climdata
def dry_matter_32pct(data, s4, tmp_files=True, year_break=None):
    """Day of 32% dry matter."""

    def _compute_dry_matter_32pct(data, s4):
        return pn.phenological_stage(
            data,
            thresh=650,
            params=PHENO_PARAMS,
            cycle_start="11-01",
            start_from=s4,
            freq="YS-NOV",
        ).astype("float32")

    data = data.sel(time=slice("1960-11-01", "1963-10-31"))
    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(
        data, _compute_dry_matter_32pct, freq="YS-NOV", filename="tmp_maizeearly_dry-matter-32pct_<YEAR>.nc"
    )
    s5 = loop(s4=s4, varname="dayofyear", tmp_files=tmp_files, year_break=year_break)
    return s5, loop


@climdata
def maturity(data, s5, tmp_files=True, year_break=None):
    """Day of maturity."""

    def _fill_missing_maturity(data, s6):
        """Fill missing maturity values with a specified value where climate data exists."""
        return xr.where(
            s6.notnull(),
            s6,
            xr.where(data.isel(time=0).notnull(), 304, np.nan),
            keep_attrs=True,
        ).astype(s6.dtype)

    def _compute_maturity(data, s5):
        return pn.phenological_stage(
            data,
            thresh=65,
            params=PHENO_PARAMS,
            cycle_start="11-01",
            start_from=s5,
            freq="YS-NOV",
        ).astype("float32")

    data = data.sel(time=slice("1960-11-01", "1963-10-31"))
    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _compute_maturity, freq="YS-NOV", filename="tmp_maizeearly_maturity_<YEAR>.nc")
    s6 = loop(s5=s5, varname="dayofyear", tmp_files=tmp_files, year_break=year_break)
    s6 = _fill_missing_maturity(data, s6)
    return s6, loop


# Define indicators
@climdata
def prcptot(data):
    """Total annual precipitation."""
    return atmos.precip_accumulation(data, freq="YS-JUL")


@climdata
def growth_frost_days(data, s1, s2, tmp_files=True, year_break=None):
    """Number of days below -6°C between emergence and beginning of stem elongation."""

    def _yearly_gfd(data, s1, s2):
        return atmos.frost_days(data, thresh="-6 degC", freq="YS-NOV", doy_bounds=(s1, s2)).astype("float32")

    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _yearly_gfd, freq="YS-NOV", filename="tmp_maizelate_fdm6_<YEAR>.nc")
    fdm6 = loop(s1=s1, s2=s2, varname="frost_days", tmp_files=tmp_files, year_break=year_break)
    return fdm6, loop


@climdata
def flowering_heat_days(data, s4, tmp_files=True, year_break=None):
    """Frequency of days above 35°C between anthesis +/- 30 days."""

    def _yearly_fhd(data, s4):
        start = days_since_to_doy(doy_to_days_since(s4) - 30)
        end = days_since_to_doy(doy_to_days_since(s4) + 30)
        return indicators.hot_days_frequency(data, bounds=(start, end), thresh="35 degC", freq="YS-NOV").astype(
            "float32"
        )

    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(
        data, _yearly_fhd, freq="YS-NOV", filename="tmp_maizelate_flowering_heat_days_<YEAR>.nc"
    )
    txge35 = loop(s4=s4, varname="hot_days_frequency", tmp_files=tmp_files, year_break=year_break)
    return txge35, loop


@climdata
def harvest_cold_days(data, s4, s6, tmp_files=True, year_break=None):
    """Frequency of days with mean daily temperature below 10°C between flowering and maturity."""

    def _yearly_tnle10(data, s4, s6):
        return indicators.cold_days_frequency(
            data, bounds=(s4, s6), doy_bounds=(s4, s6), thresh="10 degC", freq="YS-NOV"
        ).astype("float32")

    data = _rename_latlon(data)
    loop = LoopOverYearsWithPath(data, _yearly_tnle10, freq="YS-NOV", filename="tmp_maizelate_cold_days_freq_<YEAR>.nc")
    tnle10 = loop(s4=s4, s6=s6, varname="cold_days_frequency", tmp_files=tmp_files, year_break=year_break)
    return tnle10, loop


def compute(resolution="5km"):  # noqa: PLR0912, PLR0914, PLR0915
    """Compute and save all late maize climate indicators."""
    if isinstance(resolution, str):
        resolution = [resolution]

    for res in resolution:
        climDS = climateDS[f"nzlusdb_{res}"]

        for scen in climDS.scenario:
            # PHENOLOGY
            # Emergence
            fname = f"maizelate_emergence_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                s1, loop = emergence(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    freq="YS-NOV",
                    chunks={"time": xr.groupers.TimeResampler("YS-NOV")} if climDS.res == "5km" else {},
                    convert_calendar=False,
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(s1, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(s1)
            s1 = xr.open_dataarray(INDICATORPATH / fname)

            # Stem Elongation
            fname = f"maizelate_stem-elongation_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                s2, loop = stem_elongation(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    # start accumulation the day after emergence
                    s1=days_since_to_doy(doy_to_days_since(s1) + 1),
                    freq="YS-NOV",
                    chunks={"time": xr.groupers.TimeResampler("YS-NOV")} if climDS.res == "5km" else {},
                    convert_calendar=False,
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(s2, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(s2)
            s2 = xr.open_dataarray(INDICATORPATH / fname)

            # Meiosis
            fname = f"maizelate_meiosis_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                s3, loop = meiosis(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    s2=days_since_to_doy(doy_to_days_since(s2) + 1),
                    freq="YS-NOV",
                    chunks={"time": xr.groupers.TimeResampler("YS-NOV")} if climDS.res == "5km" else {},
                    convert_calendar=False,
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(s3, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(s3)
            s3 = xr.open_dataarray(INDICATORPATH / fname)

            # Anthesis
            fname = f"maizelate_anthesis_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                s4, loop = anthesis(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    s3=days_since_to_doy(doy_to_days_since(s3) + 1),
                    freq="YS-NOV",
                    chunks={"time": xr.groupers.TimeResampler("YS-NOV")} if climDS.res == "5km" else {},
                    convert_calendar=False,
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(s4, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(s4)
            s4 = xr.open_dataarray(INDICATORPATH / fname)

            # Dry Matter 32%
            fname = f"maizelate_dry-matter-32pct_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                s5, loop = dry_matter_32pct(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    s4=days_since_to_doy(doy_to_days_since(s4) + 1),
                    freq="YS-NOV",
                    chunks={"time": xr.groupers.TimeResampler("YS-NOV")} if climDS.res == "5km" else {},
                    convert_calendar=False,
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(s5, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(s5)
            s5 = xr.open_dataarray(INDICATORPATH / fname)

            # Maturity
            fname = f"maizelate_maturity_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                s6, loop = maturity(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    s5=days_since_to_doy(doy_to_days_since(s5) + 1),
                    freq="YS-NOV",
                    chunks={"time": xr.groupers.TimeResampler("YS-NOV")} if climDS.res == "5km" else {},
                    convert_calendar=False,
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(s6, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(s6)
            s6 = xr.open_dataarray(INDICATORPATH / fname)

            # CLIMATE INDICATORS
            # Total Precipitation
            fname = f"prcptot_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                prcptot_ds = prcptot(
                    climDS, scen, "pr", units="mm", chunks={"time": xr.groupers.TimeResampler("YS-JUL")}
                )
                write_netcdf(prcptot_ds, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Growth Frost Days
            fname = f"maizelate_fdm6_emergence-stemelongation_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                fdm6, loop = growth_frost_days(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tasmin",
                    s1=s1,
                    s2=s2,
                    freq="YS-NOV",
                    chunks={"time": xr.groupers.TimeResampler("YS-NOV")} if climDS.res == "5km" else {},
                    offset={"months": -4},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(fdm6, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(fdm6)

            # Flowering Heat Days
            fname = f"maizelate_txge35freq_30anthesis-anthesis30_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                txge35, loop = flowering_heat_days(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tasmax",
                    s4=s4,
                    freq="YS-NOV",
                    chunks={"time": xr.groupers.TimeResampler("YS-NOV")} if climDS.res == "5km" else {},
                    offset={"months": -4},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(txge35, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(txge35)

            # Harvest Cold Days
            fname = f"maizelate_tnle10freq_anthesis-maturity_annual_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                print(f"{fname} exists, skipping...")
            else:
                tnle10, loop = harvest_cold_days(
                    # climdata decorator params
                    climDS,
                    scen,
                    "tas",
                    s4=s4,
                    s6=s6,
                    freq="YS-NOV",
                    chunks={"time": xr.groupers.TimeResampler("YS-NOV")} if climDS.res == "5km" else {},
                    offset={"months": -4},
                    is_loop=True,
                    # LoopOverYears params
                    tmp_files=climDS.res == "5km",
                )
                write_netcdf(tnle10, INDICATORPATH / fname, progressbar=True, verbose=True)
                loop.cleanup(tnle10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compute and save all late maize climate indicators")
    parser.add_argument("--res", nargs="+", default=["5km", "1km"], help="Resolution(s) to process (e.g. 5km, 1km)")
    args = parser.parse_args()
    compute(args.res)

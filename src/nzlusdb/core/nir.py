"""Module with functions related to Net Irrigation Requirements (NIR)."""

import click
import numpy as np
import xarray as xr
import xclim
from xclim.core.calendar import (
    DayOfYearStr,
    _doy_days_since_doys,  # noqa: PLC2701
    days_since_to_doy,
    doy_from_string,
    doy_to_days_since,
    get_calendar,
)
from xclim.indicators import atmos

from nzlusdb.core import indicators
from nzlusdb.core.climdataset import TIMEPERIOD, climateDS, select_hist_proj
from nzlusdb.suitability.indicators import INDICATORPATH
from nzlusdb.utils import write_netcdf

xclim.set_options(as_dataset=False)


class KcParameters:
    """Class to hold Kc parameters for a specific crop."""

    def __init__(self, start_date, stage_values, stage_lengths, height, freq="YS-JUL"):
        self.start_date = start_date
        self.stage_values = stage_values
        self.stage_lengths = stage_lengths
        self.height = height
        self.freq = freq

    def stages_to_be_adjusted(self):
        """Stages that should be adjusted based on climatic conditions."""
        tobe_adjusted = ["mid"]  # always adjust mid stage
        # if end stage is senescence or drydown phase (>=0.45), no adjustment (see Allen et al., 1998)
        if self.stage_values["end"] >= 0.45:  # noqa: PLR2004
            tobe_adjusted.append("end")
        return tobe_adjusted

    def _start_end(self, stage):
        """Get the start and end days of a given stage of the growing season."""
        if stage not in self.stage_lengths:
            raise ValueError(f"Stage '{stage}' is not defined in stage_lengths.")
        start = sum(list(self.stage_lengths.values())[: list(self.stage_lengths.keys()).index(stage)])
        end = start + self.stage_lengths[stage]
        return start, end


def doys_from_string(
    doy_str: str,
    da: xr.DataArray,
    freq: str | None = None,
) -> xr.DataArray:
    """Get the day-of-year corresponding to the `doy_str` for each period defined by `freq`."""
    if freq is not None:
        da = da.resample(time=freq).first()
        bnds = da.time.resample(time=freq).first()
        years = bnds.time.dt.year.values
    else:
        years = da.time.dt.year.values
    cal = get_calendar(da)
    doys = [doy_from_string(doy_str, year=y, calendar=cal) for y in years]

    return xr.DataArray(doys, coords={"time": da.time if freq is None else bnds.time}, dims=["time"])


def daily_doy_to_days_since(
    da: xr.DataArray,
    start: DayOfYearStr | None = None,
    calendar: str | None = None,
) -> xr.DataArray:
    """Update `xclim.core.calendar.doy_to_days_since` to use daily data."""
    base_calendar = get_calendar(da)
    calendar = calendar or da.attrs.get("calendar", base_calendar)
    dac = da.convert_calendar(calendar)

    _, start_doy, doy_max = _doy_days_since_doys(dac.time, start)

    # 2cases:
    # val is a day in the same year as its index : da - offset
    # val is a day in the next year : da + doy_max - offset
    out = xr.where(dac >= start_doy, dac, dac + doy_max) - start_doy
    out.attrs.update(da.attrs)
    if start is not None:
        out.attrs.update(units=f"days after {start}")
    else:
        starts = np.unique(out.time.dt.strftime("%m-%d"))
        if len(starts) == 1:
            out.attrs.update(units=f"days after {starts[0]}")
        else:
            out.attrs.update(units="days after time coordinate")

    out.attrs.pop("is_dayofyear", None)
    out.attrs.update(calendar=calendar)
    return out.convert_calendar(base_calendar).rename(da.name)


def climate_kc_adjustement(kc, windspd, rhmin, height):
    """Adjust Kc values based on climatic conditions and crop height, following Allen et al. (1998) formula."""
    if height < 0.1:  # similar to grass, no adjustment #  noqa: PLR2004
        return kc
    return kc + (0.04 * (windspd - 2) - 0.004 * (rhmin - 45)) * (height / 3) ** 0.3


def open_nir_inputs(variable, scenario, resolution, freq="YS-JUL", as_noleap=True):
    """
    Open NIR input variables from netCDF files.

    Parameters
    ----------
    variable : {"etp", "peff", "hursmin", "windspd"}
        The name of the variable to open.
    scenario : {"historical", "ssp126", "ssp245", "ssp370", "ssp585"}
        The climate scenario for which the variable should be opened.
    resolution : {"25km", "5km"}
        The spatial resolution of the variable to open.
    freq : str, optional
        The frequency to use when selecting the data with `select_hist_proj`. Default is "YS-JUL".
    as_noleap : bool, optional
        Whether to convert the calendar of the opened data to "noleap". Default is True.

    Returns
    -------
    xr.DataArray
        The requested variable as an `xr.DataArray`.
    """
    varname = {
        "etp": "evspsblpot",
        "peff": "daily_effective_precipitation",
        "hursmin": "minimum_relative_humidity",
        "windspd": "sfcWind",
    }.get(variable, None)
    variable = "wind_speed_2m" if variable == "windspd" else variable

    fname = f"{variable}_daily_historical_{resolution}.nc"
    fp = [INDICATORPATH / fname]
    if scenario != "historical":
        fp.append(INDICATORPATH / fname.replace("historical", scenario))

    da = xr.open_mfdataset(fp, combine="by_coords")[varname]
    period = "projection" if scenario != "historical" else "historical"
    da = da.rename({"latitude": "lat", "longitude": "lon"}) if "latitude" in da.dims else da
    da = da.convert_calendar("noleap") if as_noleap else da
    return select_hist_proj(da, period=period, start_date=TIMEPERIOD[0], end_date=TIMEPERIOD[1], freq=freq)


def compute_windspd_hursmin_mean(kc_params: KcParameters, resolution: str, overwrite: bool = False):  # noqa: PLR0914
    """
    Compute wind speed and minimum relative humidity for Kc adjustment.

    Parameters
    ----------
    kc_params : KcParameters
        The Kc parameters for the crop.
    resolution : str
        The spatial resolution of the data to load. Must be one of {"5km", "1km"}.
    overwrite : bool, optional
        Whether to overwrite existing output files. Default is False.
    """
    if isinstance(resolution, str):
        resolution = [resolution]

    tobe_adjusted = kc_params.stages_to_be_adjusted()
    freq = kc_params.freq
    start_date = kc_params.start_date
    chunks = {"time": xr.groupers.TimeResampler(freq)}

    for res in resolution:
        climDS = climateDS[f"nzlusdb_{res}"]

        # for scen in climDS.scenario:
        for scen in ["historical"]:
            hursmin = open_nir_inputs("hursmin", scen, climDS.res, freq=freq).convert_calendar("noleap")
            windspd = open_nir_inputs("windspd", scen, climDS.res, freq=freq).convert_calendar("noleap")
            doys = doys_from_string(start_date, hursmin.time, freq=freq)

            for stage in tobe_adjusted:
                start_stage, end_stage = kc_params._start_end(stage)
                start = days_since_to_doy(doy_to_days_since(doys) + start_stage)
                end = days_since_to_doy(doy_to_days_since(doys) + end_stage)

                # Compute mean wind speed for the stage
                fname = f"windspd_{start_date}_{start_stage}-{end_stage}_{freq}_{scen}_{climDS.res}.nc"
                if (INDICATORPATH / fname).exists() and not overwrite:
                    click.echo(f"{fname} exists, skipping...")
                else:
                    wind_mean = atmos.sfcWind_mean(
                        windspd.chunk(chunks), doy_bounds=(start, end), freq=freq, include_bounds=(True, False)
                    )
                    write_netcdf(wind_mean, INDICATORPATH / fname, progressbar=True, verbose=True)

                # Compute mean minimum relative humidity for the stage
                fname = f"hursmin_{start_date}_{start_stage}-{end_stage}_{freq}_{scen}_{climDS.res}.nc"
                if (INDICATORPATH / fname).exists() and not overwrite:
                    click.echo(f"{fname} exists, skipping...")
                else:
                    hursmin_mean = indicators.hursmin_mean(
                        hursmin.chunk(chunks), doy_bounds=(start, end), freq=freq, include_bounds=(True, False)
                    )
                    write_netcdf(hursmin_mean, INDICATORPATH / fname, progressbar=True, verbose=True)


class KcCurve:
    """
    Class to compute the crop coefficient (Kc) curve from the crop Kc parameters.

    Parameters
    ----------
    kc_params : KcParameters
        Crop coefficient parameters for the crop.
    """

    def __init__(self, kc_params: KcParameters):
        self.start_date = kc_params.start_date
        self.stage_values = kc_params.stage_values
        self.stage_lengths = kc_params.stage_lengths
        self.height = kc_params.height
        self.freq = kc_params.freq
        self.tobe_adjusted = kc_params.stages_to_be_adjusted()

    def curve(self, like, scenario: str, resolution: str) -> xr.DataArray:
        """
        Compute the crop coefficient (Kc) curve based on the crop Kc parameters for a given scenario and resolution.

        Parameters
        ----------
        like : xr.DataArray
            A DataArray with the same dimensions as the desired output Kc curve.
        scenario : str
            The climate scenario to use to open variables for Kc adjustment.
        resolution : str
            The spatial resolution to use to open variables for Kc adjustment.

        Returns
        -------
        xr.DataArray
            A DataArray containing the computed crop coefficient (Kc) curve with
            the same dimensions as the input `like` DataArray.
        """
        daysince = daily_doy_to_days_since(like.time.dt.dayofyear, start=self.start_date)
        like_chunks = {k: v for k, v in like.chunksizes.items() if k != "time"}

        # empty array to hold the crop coefficient values
        kc = xr.full_like(like, fill_value=np.nan).rename("crop_coefficient")

        # init stage
        start, end = self._start_end("init")
        kcinit = self.stage_values["init"]
        kc = xr.where((daysince >= start) & (daysince < end), kcinit, kc)

        # mid stage
        start, end = self._start_end("mid")
        kcmid = self.adjust("mid", scenario, resolution).chunk(like_chunks)
        if isinstance(kcmid, xr.DataArray):
            kcmid = kcmid.reindex(time=like.time, method="ffill")
        kc = xr.where((daysince >= start) & (daysince < end), kcmid, kc)

        # end stage
        start, end = self._start_end("end")
        kcend = self.adjust("end", scenario, resolution).chunk(like_chunks)
        if isinstance(kcend, xr.DataArray):
            kcend = kcend.reindex(time=like.time, method="ffill")
        kc = xr.where(daysince == end, kcend, kc)

        # interpolate missing values
        kc = kc.chunk(time=-1).interpolate_na(dim="time", method="linear")

        # mask out values outside the growing season
        return kc.where((daysince >= 0) & (daysince <= end))

    def adjust(self, stage: str, scenario: str, resolution: str) -> float | xr.DataArray:
        """
        Adjust the crop coefficient (Kc) value for a given stage based on wind speed and minimum relative humidity.

        Parameters
        ----------
        stage : str
            The growth stage to adjust (e.g., "init", "mid", "end").
        scenario : str
            The climate scenario to use for the Kc adjustment.
        resolution : str
            The spatial resolution to use for the Kc adjustment.

        Returns
        -------
        float | xr.DataArray
            The adjusted crop coefficient (Kc) value for the specified stage.
        """
        if stage not in self.tobe_adjusted:
            return self.stage_values[stage]

        windspd, hursmin = self.open_windspd_hursmin_mean(stage, scenario, resolution)
        return climate_kc_adjustement(self.stage_values[stage], windspd, hursmin, self.height)

    def open_windspd_hursmin_mean(
        self, stage: str, scenario: str, resolution: str
    ) -> tuple[xr.DataArray, xr.DataArray]:
        """
        Open the wind speed and minimum relative humidity data for a given stage, scenario, and resolution.

        Parameters
        ----------
        stage : str
            The growth stage to retrieve data for (e.g., "init", "mid", "end").
        scenario : str
            The climate scenario to use for the data retrieval.
        resolution : str
            The spatial resolution to use for the data retrieval.

        Returns
        -------
        tuple[xr.DataArray, xr.DataArray]
            A tuple containing the wind speed and minimum relative humidity DataArrays.
        """

        def _preprocess(da: xr.DataArray) -> xr.DataArray:
            """Rename dimensions to standard names and convert calendar to 'noleap'."""
            da = da.rename({"latitude": "lat", "longitude": "lon"}) if "latitude" in da.dims else da
            return da.convert_calendar("noleap")

        start, end = self._start_end(stage)

        # wind speed
        fname = f"windspd_{self.start_date}_{start}-{end}_{self.freq}_{scenario}_{resolution}.nc"
        if (INDICATORPATH / fname).exists():
            windspd = _preprocess(xr.open_dataarray(INDICATORPATH / fname))
        else:
            raise FileNotFoundError(
                f"{INDICATORPATH / fname} not found. Please run compute_windspd_hursmin_mean() first."
            )

        # minimum relative humidity
        fname = f"hursmin_{self.start_date}_{start}-{end}_{self.freq}_{scenario}_{resolution}.nc"
        if (INDICATORPATH / fname).exists():
            hursmin = _preprocess(xr.open_dataarray(INDICATORPATH / fname))
        else:
            raise FileNotFoundError(
                f"{INDICATORPATH / fname} not found. Please run compute_windspd_hursmin_mean() first."
            )

        return windspd, hursmin

    def _start_end(self, stage: str) -> tuple[int, int]:
        """Return the start and end days since the start of the growing season for a given stage."""
        if stage not in self.stage_lengths:
            raise ValueError(f"Stage '{stage}' not found in stage_lengths.")
        start = sum(list(self.stage_lengths.values())[: list(self.stage_lengths.keys()).index(stage)])
        end = start + self.stage_lengths[stage]
        return start, end

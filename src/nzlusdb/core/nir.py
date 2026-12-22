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


class KcCurve:
    """
    Kc crop coefficient class.

    Parameters
    ----------
    start_date : DayOfYearStr
        The day of year corresponding to the start of the growing season.
    stage_values : dict[str, float]
        The Kc values for each stage of the growing season. Keys must be "init", "mid" and "end".
    stage_lengths : dict[str, int]
        The length in days of each stage of the growing season. Keys must be "init", "dev", "mid" and "end".
    height : float | int
        The height of the crop in meters, used for climatic adjustment of Kc values.
    time : xr.DataArray
        The time coordinate of the data for which the Kc curve will built.

    Methods
    -------
    curve(like) -> xr.DataArray
        Build the Kc curve as an `xr.DataArray` with the same coordinates as `like`.
    adjust(windspd, rhmin) -> None
        Adjust `mid ` and `end` Kc values base on climatic conditions.
    """

    def __init__(
        self,
        start_date: DayOfYearStr,
        stage_values: dict[str, float],
        stage_lengths: dict[str, int],
        height: float | int,
        time: xr.DataArray,
        freq: str | None = None,
    ):
        self.start_date = start_date
        self.stage_values = stage_values
        self.stage_lengths = stage_lengths
        self.height = height
        self.freq = freq or "YS-JUL"
        self._to_be_adjusted()
        self._get_stages_start_end()
        self._get_days_since(time)

    @property
    def start_date(self):
        """The day of year corresponding to the start of the growing season."""
        return self._start_date

    @start_date.setter
    def start_date(self, value):
        self._start_date = value

    @property
    def stage_values(self):
        """The Kc values for each stage of the growing season."""
        return self._stage_values

    @stage_values.setter
    def stage_values(self, value):
        if not all(k in value for k in ["init", "mid", "end"]):
            raise ValueError("stage_values must contain keys 'init', 'mid' and 'end'")
        self._stage_values = value

    @property
    def stage_lengths(self):
        """The length in days of each stage of the growing season."""
        return self._stage_lengths

    @stage_lengths.setter
    def stage_lengths(self, value):
        if not all(k in value for k in ["init", "dev", "mid", "end"]):
            raise ValueError("stage_lengths must contain keys 'init', 'dev', 'mid' and 'end'")
        self._stage_lengths = value

    @property
    def height(self):
        """The height of the crop in meters, used for climatic adjustment of Kc values."""
        return self._height

    @height.setter
    def height(self, value):
        if value < 0:
            raise ValueError("height must be a positive value")
        elif value > 15:  # likely a unit error, as 15m is a very high crop, raise a warning # noqa: PLR2004
            raise UserWarning("height value seems very high, please check the units")
        self._height = value

    @property
    def freq(self):
        """The time frequency of the growing season corresponding to the start of the month of the `start_date`."""
        return self._freq

    @freq.setter
    def freq(self, value):
        if value not in [
            f"YS-{m}" for m in ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
        ]:
            raise ValueError("`freq` must be a annual frequency anchored start of a month (e.g., `YS-JAN`, `YS-JUL`).")
        self._freq = value

    @property
    def tobe_adjusted(self):
        """Stages that should be adjusted based on climatic conditions."""
        return self._tobe_adjusted

    def curve(self, like) -> xr.DataArray:
        """Build the Kc curve as an `xr.DataArray` with the same coordinates as `like`."""
        kc = xr.full_like(like, fill_value=np.nan, dtype=float).rename("crop_coefficient")
        kc = xr.where(
            (self.days_since >= self.stages_start_end["init"][0])
            & (self.days_since < self.stages_start_end["init"][1]),
            self.stage_values["init"],
            kc,
        )

        kcmid = self.stage_values["mid"]
        kcend = self.stage_values["end"]
        for base_time, indexes in like.time.resample(time=self.freq).groups.items():
            grp_time = like.time[indexes]
            grp_kcmid = kcmid.sel(time=base_time) if isinstance(kcmid, xr.DataArray) else kcmid
            grp_kcend = kcend.sel(time=base_time) if isinstance(kcend, xr.DataArray) else kcend

            kc = xr.where(
                like.time.isin(grp_time)
                & (self.days_since >= self.stages_start_end["mid"][0])
                & (self.days_since < self.stages_start_end["mid"][1]),
                grp_kcmid,
                kc,
            )
            kc = xr.where(
                like.time.isin(grp_time)
                & (self.days_since >= self.stages_start_end["dev"][0])
                & (self.days_since < self.stages_start_end["dev"][1]),
                self.stage_values["init"]
                + (grp_kcmid - self.stage_values["init"])
                * (self.days_since - self.stages_start_end["dev"][0])
                / (self.stages_start_end["dev"][1] - self.stages_start_end["dev"][0]),
                kc,
            )
            kc = xr.where(
                like.time.isin(grp_time) & (self.days_since == self.stages_start_end["end"][0]), grp_kcend, kc
            )
            kc = xr.where(
                like.time.isin(grp_time)
                & (self.days_since >= self.stages_start_end["end"][0])
                & (self.days_since < self.stages_start_end["end"][1]),
                grp_kcmid
                - (grp_kcmid - grp_kcend)
                * (self.days_since - self.stages_start_end["end"][0])
                / (self.stages_start_end["end"][1] - self.stages_start_end["end"][0]),
                kc,
            )
        return kc

    def adjust(self, windspd, rhmin):
        """Adjust `mid ` and `end` Kc values base on climatic conditions."""
        self.stage_values["mid"] = self._adjust_stage("mid", windspd, rhmin)
        # senescence or drydown phase, no adjustment (see Allen et al., 1998)
        if self.stage_values["end"] >= 0.45:  # noqa: PLR2004
            self.stage_values["end"] = self._adjust_stage("end", windspd, rhmin)

    def _adjust_stage(self, stage: str, windspd: xr.DataArray, rhmin: xr.DataArray) -> float | xr.DataArray:
        """Adjust the Kc value of a given stage based on climatic conditions."""
        if stage not in ["mid", "end"]:
            return self.stage_values[stage]
        rhmin_stage = self._stage_mean(rhmin, stage, freq=self.freq)
        windspd_stage = self._stage_mean(windspd, stage, freq=self.freq)
        return climate_kc_adjustement(self.stage_values[stage], windspd_stage, rhmin_stage, self.height)

    def _stage_mean(self, da: xr.DataArray, stage: str, freq: str) -> xr.DataArray:
        """Calculate the mean of a input variable over the period corresponding to a given stage."""
        start, end = self.stages_start_end[stage]
        return da.where((self.days_since >= start) & (self.days_since < end)).resample(time=freq).mean()

    def _to_be_adjusted(self) -> bool:
        """Stages that should be adjusted based on climatic conditions."""
        self._tobe_adjusted = ["mid"]
        # senescence or drydown phase, no adjustment (see Allen et al., 1998)
        if self.stage_values["end"] >= 0.45:  # noqa: PLR2004
            self._tobe_adjusted.append("end")

    def _get_stages_start_end(self) -> None:
        """Create a dictionary with the start and end days of each stage of the growing season."""
        self.stages_start_end = {
            stage: (sum(list(self.stage_lengths.values())[:i]), sum(list(self.stage_lengths.values())[: i + 1]))
            for i, stage in enumerate(self.stage_lengths.keys())
        }

    def _get_days_since(self, time) -> None:
        """Create a dataset with the number of days since the start of the growing season for each stage."""
        self.days_since = daily_doy_to_days_since(time.dt.dayofyear, start=self.start_date)


def load_nir_inputs(variable, scenario, resolution, freq="YS-JUL"):
    """
    Load NIR input variables from netCDF files.

    Parameters
    ----------
    variable : {"etp", "peff", "hursmin", "windspd"}
        The name of the variable to load.
    scenario : {"historical", "ssp126", "ssp245", "ssp370", "ssp585"}
        The climate scenario for which to load the variable.
    resolution : {"25km", "5km"}
        The spatial resolution of the data to load.
    freq : str, optional
        The frequency to use when selecting the data with `select_hist_proj`. Default is "YS-JUL".

    Returns
    -------
    xr.DataArray
        The requested variable as an `xr.DataArray`.
    """
    if variable == "windspd":
        variable = "wind_speed_2m"
    fname = f"{variable}_daily_{scenario}_{resolution}.nc"
    if scenario == "historical":
        da = xr.open_dataarray(INDICATORPATH / fname)
    else:
        da = xr.concat(
            [
                xr.open_dataarray(INDICATORPATH / fname.replace(scenario, "historical")),
                xr.open_dataarray(INDICATORPATH / fname),
            ],
            dim="time",
        )
    period = "projection" if scenario != "historical" else "historical"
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
            hursmin = load_nir_inputs("hursmin", scen, climDS.res, freq=freq).convert_calendar("noleap")
            windspd = load_nir_inputs("windspd", scen, climDS.res, freq=freq).convert_calendar("noleap")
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

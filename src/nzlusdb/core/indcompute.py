"""Climate indicators computation module."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import xarray as xr
import xclim.compute as xcc
from xclim.compute.generic import count_domain_occurrences, count_occurrences, statistics, to_agg_units
from xclim.core import Condition, Freq
from xclim.core.calendar import doy_to_days_since, get_calendar, select_time
from xclim.core.units import (
    Quantified,
    convert_units_to,
    declare_relative_units,
    declare_units,
    pint2cfattrs,
    units2pint,
)


@declare_units(tasmax="[temperature]")
def day_full_bloom(
    tasmax: xr.DataArray,
    freq: str = "YS",
) -> xr.DataArray:
    """
    Day of full bloom for apple.

    The day of full bloom is computed as a function of the mean maximum temperature
    in August and September following the formula from Hall et al. (2018):

    Parameters
    ----------
    tasmax : xr.DataArray
        Maximum temperature.
    freq : str, optional
        Resampling frequency.

    Returns
    -------
    xr.DataArray
        Day of the year of full bloom.

    Warnings
    --------
    This indices is specific to apple grown in New Zealand.

    References
    ----------
    Hall, A.; Stanley, J.; Müller, K.; van den Dijssel, C. Criteria for Defining Climatic Suitability
    of Horticultural Crops; Client Report for the Ministry for Primary Industries; Plant & Food Research:
    Auckland, New Zealand, 2018.

    """
    tasmax = select_time(convert_units_to(tasmax, "degC"), month=[8, 9])
    tasmax = tasmax.resample(time=freq).mean()
    out = (367 - 5.5 * tasmax).round()
    out = out.assign_attrs(units="", is_dayofyear=np.int32(1), get_calendar=get_calendar(tasmax))
    return out


@declare_units(tas="[temperature]")
def day_budbreak(
    tas: xr.DataArray,
    freq: str = "YS",
) -> xr.DataArray:
    """
    Day of budbreak for kiwifruit.

    The day of budbreak is computed as a function of the mean temperature
    from May to July following the formula from Vetharaniam et al. (2022):

    Parameters
    ----------
    tas : xr.DataArray
        Mean temperature.
    freq : str, optional
        Resampling frequency.

    Returns
    -------
    xr.DataArray
        Day of the year of budbreak.

    Warnings
    --------
    This indices is specific to kiwifruit grown in New Zealand.

    References
    ----------
    Vetharaniam, I., Müller, K., Stanley, J., Van den Dijssel, C., Timar, L., & Cummins, M. (2021).
    Modelling the effect of climate change on land suitability for growing perennial crops (p. 362).
    A Plant & Food Research report prepared for: Ministry for Primary Industries. Milestone No. 87023 & 73685.
    Contract  No. 34671. Job code: P/405421/01. PFR SPTS No. 20712.
    """
    tas = select_time(convert_units_to(tas, "degC"), month=[5, 6, 7]).resample(time=freq).mean()
    out = np.minimum(335, 225 + np.exp(0.267 * tas)).round()
    out = out.assign_attrs(units="", is_dayofyear=np.int32(1), get_calendar=get_calendar(tas))
    return out


@declare_units(tasmin="[temperature]")
def frost_survival(
    tasmin: xr.DataArray,
    weights: xr.DataArray | int | float = 1,
    func: Callable | None = None,
    fparams: dict | None = None,
    freq: str = "YS",
):
    """
    Frost survival computed as a function of minimum temperature.

    Parameters
    ----------
    tasmin : xr.DataArray
        Minimum temperature.
    weights : xr.DataArray, optional
        Weights to apply to daily survival probabilities. Default is 1 (no weighting).
    func : Callable, optional
        Function to compute daily survival probabilities.
    fparams : dict, optional
        Parameters to pass to `func`.
    freq : str, optional
        Resampling frequency. Default is "YS".

    Returns
    -------
    xr.DataArray
        Frost survival.

    References
    ----------
    Vetharaniam, I., Müller, K., Stanley, C. J., van den Dijssel, C., Timar, L., & Clothier, B. (2022).
    Modelling Continuous Location Suitability Scores and Spatial Footprint of Apple and Kiwifruit in New Zealand.
    Land, 11(9), Article 9. https://doi.org/10.3390/land11091528
    """
    tasmin = convert_units_to(tasmin, "degC")

    out = xr.apply_ufunc(
        func,
        tasmin,
        kwargs=fparams,
        dask="parallelized",
        output_dtypes="float32",
    )

    out = (out**weights).resample(time=freq).prod("time")
    out = out.assign_attrs(units="")
    return out


@declare_units(tasmax="[temperature]")
def tasmax_survival(
    tasmax: xr.DataArray,
    weights: xr.DataArray | int | float = 1,
    func: Callable | None = None,
    fparams: dict | None = None,
    freq: str = "YS",
):
    """
    Survival rate computed as a function of daily maximum temperature.

    Parameters
    ----------
    tasmax : xr.DataArray
        Maximum temperature.
    weights : xr.DataArray, optional
        Weights to apply to daily survival probabilities. Default is 1 (no weighting).
    func : Callable, optional
        Function to compute daily survival probabilities.
    fparams : dict, optional
        Parameters to pass to `func`.
    freq : str, optional
        Resampling frequency. Default is "YS".

    Returns
    -------
    xr.DataArray
        Survival rate.

    References
    ----------
    Vetharaniam, I., Müller, K., Stanley, C. J., van den Dijssel, C., Timar, L., & Clothier, B. (2022).
    Modelling Continuous Location Suitability Scores and Spatial Footprint of Apple and Kiwifruit in New Zealand.
    Land, 11(9), Article 9. https://doi.org/10.3390/land11091528
    """
    tasmax = convert_units_to(tasmax, "degC")

    out = xr.apply_ufunc(func, tasmax, kwargs=fparams, dask="parallelized", output_dtypes="float32")

    out = (out**weights).resample(time=freq).prod("time")
    out = out.assign_attrs(units="")
    return out


@declare_units(tas="[temperature]", low="[temperature]", high="[temperature]")
def chilling_hours(
    tas: xr.DataArray, low: Quantified = "-1E3 degC", high: Quantified = "7 degC", freq: str = "YS"
) -> xr.DataArray:
    r"""
    Chilling hours.

    Number of hours where the hourly temperature is within low and high thresholds.

    Parameters
    ----------
    tas : xarray.DataArray
        Mean hourly temperature.
    low : Quantified
        Lower temperature threshold.
    high : Quantified
        Upper temperature threshold.
    freq : str
        Resampling frequency.

    Returns
    -------
    xarray.DataArray, [time]
        Chilling hours.
    """
    out = count_domain_occurrences(tas, low, high, freq)
    return to_agg_units(out, tas, "count")


@declare_units(hurs="[]")
def cracking_survival(
    hurs: xr.DataArray,
    weights: xr.DataArray | int | float = 1,
    func: Callable | None = None,
    fparams: dict | None = None,
    freq: str = "YS",
):
    """
    Cracking survival computed as a function of daily relative humidity.

    Parameters
    ----------
    hurs : xr.DataArray
        Relative humidity.
    weights : xr.DataArray, optional
        Weights to apply to daily survival probabilities. Default is 1 (no weighting).
    func : Callable, optional
        Function to compute daily survival probabilities.
    fparams : dict, optional
        Parameters to pass to `func`.
    freq : str, optional
        Resampling frequency. Default is "YS".

    Returns
    -------
    xr.DataArray
        Cracking survival.

    References
    ----------
    Vetharaniam, I., Müller, K., Stanley, J., Van den Dijssel, C., Timar, L., & Cummins, M. (2021).
    Modelling the effect of climate change on land suitability for growing perennial crops (p. 362).
    A Plant & Food Research report prepared for: Ministry for Primary Industries. Milestone No. 87023 & 73685.
    Contract  No. 34671. Job code: P/405421/01. PFR SPTS No. 20712.
    """
    tasmax = convert_units_to(hurs, "%")

    out = xr.apply_ufunc(
        func,
        tasmax,
        kwargs=fparams,
        dask="parallelized",
        output_dtypes="float32",
    )

    out = (out**weights).resample(time=freq).prod("time")
    out = out.assign_attrs(units="")
    return out


@declare_units(tasmax="[temperature]", thresh="[temperature]")
def hot_days_frequency(
    tasmax: xr.DataArray,
    bounds: tuple[xr.DataArray, xr.DataArray],
    thresh: Quantified = "25 degC",
    freq: str = "YS",
):
    """
    Frequency of hot days over a period.

    Parameters
    ----------
    tasmax : xr.DataArray
        Daily maximum temperature.
    thresh : Quantified
        Temperature threshold to define a hot day.
    freq : str, optional
        Resampling frequency. Default is "YS".
    bounds : tuple[xr.DataArray, xr.DataArray]
        Start and end day of year bounds to compute the frequency over.

    Returns
    -------
    xr.DataArray
        Frequency of hot days over the specified period, in percentage.
    """
    hd = xcc.hot_days(tasmax, thresh=thresh, freq=freq)
    period_length = doy_to_days_since(bounds[1]).fillna(365) - doy_to_days_since(bounds[0]).fillna(0) + 1
    return (hd / period_length * 100).clip(min=0, max=100).assign_attrs(units="%")


@declare_units(tas="[temperature]", thresh="[temperature]")
def cold_days(tas: xr.DataArray, thresh: Quantified = "10 degC", freq: str = "YS", **indexer) -> xr.DataArray:
    r"""
    Cold days index.

    Number of days where daily mean temperatures are below a threshold temperature.

    Parameters
    ----------
    tas : xr.DataArray
        Mean daily temperature.
    thresh : Quantified
        Cooling temperature.
    freq : str
        Resampling frequency.
    **indexer : {dim: indexer, }, optional
        Time attribute and values over which to subset the array. See :py:func:`xclim.core.calendar.select_time`.

    Returns
    -------
    xr.DataArray, [time]
        Cold days index.
    """
    return count_occurrences(tas, condition="<", thresh=thresh, freq=freq, **indexer)


@declare_units(tas="[temperature]", thresh="[temperature]")
def cold_days_frequency(
    tas: xr.DataArray,
    bounds: tuple[xr.DataArray, xr.DataArray],
    thresh: Quantified = "0 degC",
    freq: str = "YS",
    **indexer,
):
    """
    Frequency of cold days over a period.

    Parameters
    ----------
    tas : xr.DataArray
        Daily mean temperature.
    thresh : Quantified
        Temperature threshold to define a frost day.
    freq : str, optional
        Resampling frequency. Default is "YS".
    bounds : tuple[xr.DataArray, xr.DataArray]
        Start and end day of year bounds to compute the frequency over.
    **indexer : {dim: indexer, }, optional
        Time attribute and values over which to subset the array. See :py:func:`xclim.core.calendar.select_time`.

    Returns
    -------
    xr.DataArray
        Frequency of frost days over the specified period, in percentage.
    """
    cd = count_occurrences(tas, condition="<", thresh=thresh, freq=freq, **indexer)
    period_length = doy_to_days_since(bounds[1]).fillna(365) - doy_to_days_since(bounds[0]).fillna(0) + 1
    return (cd / period_length * 100).clip(min=0, max=100).assign_attrs(units="%")


@declare_units(pr="[precipitation]")
def daily_effective_precipitation(pr: xr.DataArray) -> xr.DataArray:
    """
    Daily effective precipitation.

    A simple estimate of effective precipitation based on USDA soil conservation method as cited in Smith (1992).
    # Smith, M. (1992). CROPWAT: A computer program for irrigation planning and management. FAO.

    Parameters
    ----------
    pr : xr.DataArray
        Daily precipitation.

    Returns
    -------
    xr.DataArray
        Daily effective precipitation.

    References
    ----------
    Oumarou Abdoulaye, A., Lu, H., Zhu, Y., Alhaj Hamoud, Y., & Sheteiwy, M. (2019).
    The Global Trend of the Net Irrigation Water Requirement of Maize from 1960 to 2050.
    Climate, 7(10), Article 10. https://doi.org/10.3390/cli7100124
    """
    # Original formula for monthly effective precipitation:
    # peff = ptot * (125 - 0.2 * ptot) / 125 for ptot < 250mm and
    # peff = 125 + 0.1 * ptot for ptot > 250mm

    # Modified formula for daily effective precipitation cited in Oumarou et al. (2019):
    # peff = pr * (4.17 - 0.2 * pr) / 4.17 for pr < 8.2mm and
    # peff = 4.17 + 0.1 * pr for pr >= 8.3mm

    pr = convert_units_to(pr, "mm/day", context="hydro")
    out = xr.where(pr < 8.2, pr * (4.17 - 0.2 * pr) / 4.17, 4.17 + 0.1 * pr)  # noqa: PLR2004
    return out.assign_attrs(units="mm/day")


@declare_units(
    tasmin="[temperature]",
    tasmax="[temperature]",
)
def minimum_relative_humidity(
    tasmin: xr.DataArray,
    tasmax: xr.DataArray,
) -> xr.DataArray:
    """
    Minimum relative humidity.

    Approximation of minimum relative humidity when dewpoint temperature is not available, computed as a
    function of daily minimum and maximum temperatures following Eq. 64 in Allen et al. (1998).

    Parameters
    ----------
    tasmin : xr.DataArray
        Daily minimum temperature.
    tasmax : xr.DataArray
        Daily maximum temperature.

    Returns
    -------
    xr.DataArray, [%]
        Minimum relative humidity.

    References
    ----------
    Allen, R. G., Pereira, L. S., Raes, D., & Smith, M. (1998). Crop Evapotranspiration: Guidelines for
    computing crop water requirements (No. 56; FAO Irrigation and Drainage Paper).
    """
    es_min = xcc.saturation_vapor_pressure(tasmin)
    es_max = xcc.saturation_vapor_pressure(tasmax)
    rh_min = 100 * es_min / es_max
    return rh_min.clip(min=0, max=100).assign_attrs(units="%")


@declare_relative_units(thresh="<data>")
def cumulative_difference(data: xr.DataArray, condition: Condition, thresh: Quantified, freq: Freq | None, **indexer):
    """
    Modified version of `xclim.compute.generic.integrated_difference` to compute daily cumulative difference.

    If ``condition`` is ">", then the difference is taken as ``data - thresh``. The inverse
    is done for "<". Values below zero are removed from the integral. "Integral" means summed
    difference are multiplied by the timestep length.

    Parameters
    ----------
    data : xr.DataArray
        Data.
    condition : {">", "gt", "<", "lt", ">=", "ge", "<=", "le"}
        Logical comparison operator.
    thresh : Quantified
        The value threshold.
    freq : Freq, optional
        Resampling frequency defining the periods as defined in :ref:`timeseries.resampling`.
        If None, the time dimension is completely reduced.
    **indexer : {dim: indexer, }, optional
        Time attribute and values over which to subset the array. See :py:func:`xclim.core.calendar.select_time`.

    Returns
    -------
    xr.DataArray, [data][time]
        Integral of the differences when {data} {condition} {thresh}.
    """
    thresh = convert_units_to(thresh, data, context="infer")

    if condition in ["<", "<=", "lt", "le"]:
        diff = (thresh - data).clip(0)
    elif condition in [">", ">=", "gt", "ge"]:
        diff = (data - thresh).clip(0)
    else:
        raise NotImplementedError(f"Condition not supported: '{condition}'.")

    diff.attrs.update(pint2cfattrs(units2pint(data.attrs["units"]), is_difference=True))
    out_units = units2pint(data.attrs["units"]) * units2pint("days")
    return statistics(diff, statistic="cumsum", freq=freq, out_units=out_units, **indexer)


@declare_relative_units(thresh="<data>")
def count_occurrences_in_period(
    data: xr.DataArray,
    condition: Condition,
    thresh: Quantified,
    period_freq: Freq,
    period_condition: Condition,
    period_thresh,  # Quantified, not use to avoid issue when declaring units on top of relative units
    freq: Freq,
    **indexer,
):
    """
    Count the number of periods where occurrences meet a threshold.

    Parameters
    ----------
    data : xr.DataArray
        Input data.
    condition : {">", "<", ">=", "<=", "gt", "lt", "ge", "le"}
        Logical comparison operator for occurrences. Comparison is done as ``data {condition} thresh``.
    thresh : Quantified
        Occurrence threshold value. Should have the same dimensionality as data.
    period_freq : Freq
        The frequency defining the periods over which to count occurrences.
    period_condition : {">", "<", ">=", "<=", "gt", "lt", "ge", "le"}
        Logical comparison operator for the period count.
    period_thresh : Quantified
        Threshold value for the period count. Should have `time` dimensionality.
    freq : Freq, optional
        Resampling frequency defining the periods as defined in :ref:`timeseries.resampling`.
        If None, the time dimension is completely reduced.
    **indexer : {dim: indexer, }, optional
        Time attribute and values over which to subset the array. See :py:func:`xclim.core.calendar.select_time`.
    """
    # number of occurrences in the period
    out = count_occurrences(data, condition=condition, thresh=thresh, freq=period_freq, **indexer)
    # periods where occurrences meet thresholds
    out = count_occurrences(out, condition=period_condition, thresh=period_thresh, freq=period_freq)
    # count of periods where occurrences meet thresholds
    units = out.attrs.get("units", "")
    out = count_occurrences(out, condition=">", thresh=f"0 {units}", freq=freq)
    return out

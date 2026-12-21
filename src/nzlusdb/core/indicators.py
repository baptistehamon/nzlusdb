"""Climate indicators module."""

from __future__ import annotations

import xclim.compute as xcc
from xclim.core.indicator import Daily
from xclim.indicators.atmos._precip import DailyPrecipNoResample, PrecipWithIndexing
from xclim.indicators.atmos._temperature import Temp, TempHourlyWithIndexing, TempWithIndexing
from xclim.indicators.convert._conversion import Converter

from nzlusdb.core import indcompute as idc


class Hurs(Daily):
    """Indicator involving daily hurs series."""

    keywords = ["humidity"]


day_full_bloom = Temp(
    title="Day of full bloom for apple",
    identifier="day_full_bloom",
    units="",
    standard_name="day_of_year",
    long_name="Last day of full bloom for apple",
    description="Last day of full bloom for apple as computed from maximum temperature in August and September.",
    abstract="The day of full bloom is computed as a function of the mean maximum temperature in August and September "
    "following the formula from Hall et al. (2018).",
    compute=idc.day_full_bloom,
)

day_budbreak = Temp(
    title="Day of budbreak for kiwifruit",
    identifier="day_budbreak",
    units="",
    standard_name="day_of_year",
    long_name="Day of budbreak for kiwifruit",
    description="Day of budbreak for kiwifruit as computed from mean temperature from May to July.",
    abstract="The day of budbreak is computed as a function of the mean temperature from May to July following the "
    "formula from Vetharaniam et al. (2022).",
    compute=idc.day_budbreak,
)

frost_survival = TempWithIndexing(
    title="Frost survival",
    identifier="frost_survival",
    units="",
    long_name="Frost survival",
    description="Frost survival computed as a function of minimum temperature.",
    abstract="Frost survival is computed as a function of minimum temperature following Vetharaniam et al. (2022).",
    compute=idc.frost_survival,
    cell_methods="time: prod",
)

sunburn_survival = TempWithIndexing(
    title="Sunburn survival",
    identifier="sunburn_survival",
    units="",
    long_name="Sunburn survival",
    description="Sunburn survival computed as a function of maximum temperature.",
    abstract="Sunburn survival is computed as a function of maximum temperature following Vetharaniam et al. (2022).",
    compute=idc.tasmax_survival,
    cell_methods="time: prod",
)

chilling_hours = TempHourlyWithIndexing(
    title="Chilling hours",
    identifier="chilling_hours",
    units="",
    long_name="Number of hours where the hourly temperature is between {low} and {high}",
    description="{freq} number of hours where the hourly temperature higher than {low} and lower or equal to {high}.",
    abstract="Number of hours with hourly temperature between lower and upper limits.",
    cell_methods="time: sum over hours",
    compute=idc.chilling_hours,
)

cracking_survival = TempWithIndexing(
    title="Cracking survival",
    identifier="cracking_survival",
    units="",
    long_name="Cracking survival",
    description="Cracking survival computed as a function of daily relative humidity.",
    abstract="Cracking survival computed as a function of daily relative humidity following Vetharaniam et al. (2021).",
    compute=idc.cracking_survival,
    cell_methods="time: prod",
)

heat_survival = TempWithIndexing(
    title="Heat survival",
    identifier="heat_survival",
    units="",
    long_name="Heat survival",
    description="Heat survival computed as a function of maximum temperature.",
    abstract="Heat survival is computed as a function of maximum temperature following Vetharaniam et al. (2021).",
    compute=idc.tasmax_survival,
    cell_methods="time: prod",
)

hot_days_frequency = TempWithIndexing(
    title="Hot days frequency",
    identifier="hot_days_frequency",
    units="%",
    long_name="Frequency of hot days where daily maximum temperature exceeds threshold {thresh}",
    description="{freq} frequency of days where the daily maximum temperature exceeds {thresh}.",
    abstract="Frequency of days where the daily maximum temperature exceeds a given threshold.",
    compute=idc.hot_days_frequency,
)

cold_days = Temp(
    title="Cold days",
    identifier="cold_days",
    units="days",
    standard_name="days_with_air_temperature_below_threshold",
    long_name="Number of days where the daily mean temperature is below threshold {thresh}",
    description="{freq} number of days where the daily mean temperature is below {thresh}.",
    abstract="Number of days where the daily mean temperature is below a given threshold.",
    cell_methods="time: sum over days",
    compute=idc.cold_days,
)

cold_days_frequency = Temp(
    title="Cold days frequency",
    identifier="cold_days_frequency",
    units="%",
    long_name="Frequency of frost days where daily mean temperature is below threshold {thresh}",
    description="{freq} frequency of days where the daily mean temperature is below {thresh}.",
    abstract="Frequency of days where the daily mean temperature is below a given threshold.",
    compute=idc.cold_days_frequency,
)

daily_effective_precipitation = DailyPrecipNoResample(
    title="Daily effective precipitation",
    identifier="daily_effective_precipitation",
    units="mm/day",
    long_name="Daily effective precipitation",
    description="Daily effective precipitation (Oumarou et al, 2019 method).",
    abstract="Daily effective precipitation following the method cited in Oumarou et al. (2019).",
    compute=idc.daily_effective_precipitation,
)

minimum_relative_humidity = Converter(
    title="Minimum relative humidity",
    identifier="minimum_relative_humidity",
    standard_name="relative_humidity",
    units="%",
    long_name="Minimum relative humidity",
    description="Approximated minimum relative humidity computed from minimum and maximum temperature.",
    abstract="Calculation of minimum relative humidity from minimum and maximum temperature using the "
    "saturation vapor pressure.",
    compute=idc.minimum_relative_humidity,
)

hot_weeks = Temp(
    title="Hot weeks",
    identifier="hot_weeks",
    units="weeks",
    standard_name="weeks_with_days_with_air_temperature_above_threshold",
    long_name="Number of weeks with more than {period_thresh} where the daily maximum temperature is above {thresh}",
    description="{freq} number of weeks with more than {period_thresh} where "
    "the daily maximum temperature is above {thresh}",
    abstract="Number of weeks where the daily maximum temperature is above a given threshold "
    "for more than a given number of days.",
    compute=idc.count_occurrences_in_period,
    cell_methods="time: sum over days",
    input={"data": "tasmax"},
    parameters={
        "condition": ">",
        "thresh": {"default": "25 °C"},
        "period_freq": "7D",
        "period_condition": ">",
        "period_thresh": {"default": "3 days"},
        "freq": {"default": "YS"},
    },
)

precip_accumulation = PrecipWithIndexing(
    title="Total accumulated precipitation (solid and liquid)",
    identifier="prcptot",
    units="mm",
    standard_name="lwe_thickness_of_precipitation_amount",
    long_name="Total accumulated precipitation",
    description="{freq} total precipitation.",
    abstract="Total accumulated precipitation.",
    cell_methods="time: sum over days",
    compute=xcc.precip_accumulation,
    parameters={"tas": None, "phase": None, "thresh": None},
)

hursmin_mean = Hurs(
    title="Mean relative humidity",
    identifier="hursmin_mean",
    units="%",
    standard_name="relative_humidity",
    long_name="Mean daily minimum relative humidity",
    description="{freq} mean of daily minimum relative humidity",
    abstract="Mean of daily minimum relative humidity.",
    cell_methods="time: mean over days",
    compute=xcc.generic.statistics,
    parameters={"statistic": "mean", "freq": {"default": "YS"}},
)

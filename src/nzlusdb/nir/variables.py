"""NIR inputs variables computation."""

import click
import xarray as xr
import xclim
from xclim.compute.helpers import wind_speed_height_conversion as _wind_speed_height_conversion
from xclim.indicators.convert import potential_evapotranspiration as _potential_evapotranspiration

from nzlusdb.core import indicators
from nzlusdb.core.climdataset import climateDS, climdata
from nzlusdb.suitability.indicators import INDICATORPATH
from nzlusdb.utils import write_netcdf

xclim.set_options(as_dataset=False)


@climdata
def potential_evapotranspiration(data: xr.Dataset) -> xr.DataArray:
    """Return potential evapotranspiration computed with the Hargreaves method."""
    return _potential_evapotranspiration(ds=data, method="hargreaves85").astype("float32")


@climdata
def daily_effective_precipitation(data):
    """Daily effective precipitation computed from daily total precipitation."""
    return indicators.daily_effective_precipitation(pr=data)


@climdata
def minimum_relative_humidity(data: xr.Dataset) -> xr.DataArray:
    """Minimum relative humidity computed from daily minimum and maximum temperature."""
    return indicators.minimum_relative_humidity(tasmin=data["tasmin"], tasmax=data["tasmax"])


@climdata
def wind_speed_height_conversion(data):
    """Convert wind speed from 10 m to 2 m height."""
    return _wind_speed_height_conversion(data, "10 m", "2 m").astype("float32")


@click.command()
@click.option(
    "-res",
    "--resolution",
    multiple=True,
    default=("5km", "1km"),
    type=click.Choice(["5km", "1km"]),
    show_default=True,
)
def compute(resolution):
    """Compute and save all NIR input variables."""
    if isinstance(resolution, str):
        resolution = [resolution]

    for res in resolution:
        climDS = climateDS[f"nzlusdb_{res}"]
        chunks = {"time": xr.groupers.TimeResampler("YS"), "realization": -1} if climDS.res == "5km" else {}

        for scen in climDS.scenario:
            # Potential Evapotranspiration
            fname = f"etp_daily_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                click.echo(f"{fname} exists, skipping...")
            else:
                etp = potential_evapotranspiration(
                    climDS, scen, ["tasmax", "tasmin"], freq="YS", units="mm/day", chunks=chunks
                )
                write_netcdf(etp, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Effective Precipitation
            fname = f"peff_daily_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                click.echo(f"{fname} exists, skipping...")
            else:
                peff = daily_effective_precipitation(climDS, scen, "pr", freq="YS", chunks=chunks)
                write_netcdf(peff, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Minimum Relative Humidity
            fname = f"hursmin_daily_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                click.echo(f"{fname} exists, skipping...")
            else:
                hursmin = minimum_relative_humidity(climDS, scen, ["tasmin", "tasmax"], freq="YS", chunks=chunks)
                write_netcdf(hursmin, INDICATORPATH / fname, progressbar=True, verbose=True)

            # Wind Speed Height Conversion
            fname = f"wind_speed_2m_daily_{scen}_{climDS.res}.nc"
            if (INDICATORPATH / fname).exists():
                click.echo(f"{fname} exists, skipping...")
            else:
                windspd = wind_speed_height_conversion(climDS, scen, "sfcWind", freq="YS", chunks=chunks)
                windspd.attrs["comment"] = "near-surface (2 meters) wind speed."
                write_netcdf(windspd, INDICATORPATH / fname, progressbar=True, verbose=True)


if __name__ == "__main__":
    compute()

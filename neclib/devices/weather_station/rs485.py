__all__ = ["RS485"]

import struct
import urllib.request
from typing import Dict
import ogameasure

import astropy.units as u

from ... import get_logger
from ...core.security import busy
from .weather_station_base import WeatherStation


class RS485(WeatherStation):
    Manufacturer = "Ultrasonic"
    Model = "RS485"

    Identifier = "host"

    def __init__(self) -> None:
        self.logger = get_logger(__name__)
        com = ogameasure.ethernet(self.Config.host, self.Config.port)
        self.weather = ogameasure.Ultrasonic.rs485(com)

    def get_temperature(self):
        data_C = self.weather.get_temp()
        data_K = (data_C * u.deg_C).to(u.K, equivalencies=u.temperature())
        return data_K

    def get_humidity(self):
        data = self.weather.get_humid()
        return data * 0.1

    def get_wind_speed(self):
        data = self.weather.get_wind_speed()
        data_Windspeed = self._units.mph_to_m_sec(data["Windspeed"]) * u.m / u.second
        return data_Windspeed * 0.1

    def get_wind_direction(self):
        data = self.weather.get_wind_dire()
        return data * u.deg

    def get_pressure(self):
        data = self.weather.get_atmos()
        return data * u.hPa

    def get_rain_rate(self):
        data = self.weather.get_rain()
        return data

    def get_in_temperature(self):
        return 0 * u.K

    def get_in_humidity(self):
        return 0
    
    def finalize(self):
        self.weather.close()
        return
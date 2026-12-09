import time
from typing import Optional, Union

import astropy.units as u
import ogameasure

from ... import get_logger
from ...core.security import busy
from ...core.units import dBm
from ...utils import skip_on_simulator
from .signal_generator_base import SignalGenerator


class APSYN420(SignalGenerator):
    """AnaPico APSYN420 signal generator controlled over Ethernet.

    Configuration items:
    host : str
        Instrument IP address.
    port : int
        SCPI socket port (18 for AnaPico socket LAN).
    """

    Manufacturer = "AnaPico"
    Model = "APSYN420"
    Identifier = "host"

    @skip_on_simulator
    def __init__(self) -> None:
        self.logger = get_logger(self.__class__.__name__)
        com = ogameasure.ethernet(self.Config.host, self.Config.port)
        self.sg = ogameasure.AnaPico.APSYN420(com)
        self.sg.use_external_reference_source()
        source = self.sg.reference_source_query()
        if source != "EXT":
            self.logger.warning(
                "External reference source was not selected (reported %r); "
                "skipping external lock check.",
                source,
            )
        elif not self.check_reference_lock_status():
            self.logger.warning(
                "External reference is configured but not locked; "
                "the active reference source is unknown. Check the 10 MHz input."
            )

    def set_freq(self, GHz: Union[int, float]) -> None:
        with busy(self, "busy"):
            self.sg.freq_set(GHz)
            time.sleep(0.1)

    def set_power(self, dBm: Union[int, float]) -> None:
        with busy(self, "busy"):
            self.sg.power_set(dBm)
            time.sleep(0.1)

    def get_freq(self) -> u.Quantity:
        with busy(self, "busy"):
            f = self.sg.freq_query()
            time.sleep(0.1)
            return f * u.Hz

    def get_power(self) -> u.Quantity:
        with busy(self, "busy"):
            power = self.sg.power_query()
            time.sleep(0.1)
            return power * dBm

    def start_output(self) -> None:
        with busy(self, "busy"):
            self.sg.output_on()
            time.sleep(0.1)

    def stop_output(self) -> None:
        with busy(self, "busy"):
            self.sg.output_off()
            time.sleep(0.1)

    def get_output_status(self) -> Optional[bool]:
        with busy(self, "busy"):
            status = self.sg.output_query()
            time.sleep(0.1)
            if status == 1:
                return True
            if status == 0:
                return False
            return None

    def check_reference_lock_status(self) -> bool:
        with busy(self, "busy"):
            status = self.sg.check_reference_lock_status()
            time.sleep(0.1)
            return status

    def finalize(self) -> None:
        self.close()

    def close(self) -> None:
        try:
            self.sg.com.close()
        except AttributeError:
            pass

"""Compatibility checks using real Home Assistant, not the unit-test stubs."""

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from custom_components.sauron.const import DOMAIN
from custom_components.sauron.coordinator import SauronCoordinator


async def test_user_flow(hass: HomeAssistant) -> None:
    """Load the real integration and display its initial configuration form."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"


async def test_real_home_assistant_types(hass: HomeAssistant) -> None:
    """Ensure the coordinator and sensor descriptions use actual HA classes."""
    from homeassistant.components.sensor import SensorEntity, SensorEntityDescription

    from custom_components.sauron.sensor import METER_SENSORS, SauronSensor

    assert issubclass(SauronCoordinator, DataUpdateCoordinator)
    assert issubclass(SauronSensor, SensorEntity)
    assert METER_SENSORS
    assert SensorEntityDescription.__module__.startswith("homeassistant.")
    for sensor in METER_SENSORS:
        assert isinstance(sensor, SensorEntityDescription), (
            type(sensor),
            type(sensor).__module__,
            SensorEntityDescription,
            type(sensor).__mro__,
            SensorEntityDescription.__mro__,
        )

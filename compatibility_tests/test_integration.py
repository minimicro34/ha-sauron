"""Compatibility checks using real Home Assistant, not the unit-test stubs."""

from homeassistant import config_entries
from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from custom_components.sauron.const import DOMAIN
from custom_components.sauron.coordinator import SauronCoordinator
from custom_components.sauron.sensor import METER_SENSORS, SauronSensor


async def test_user_flow(hass: HomeAssistant) -> None:
    """Load the real integration and display its initial configuration form."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"


async def test_real_home_assistant_types(hass: HomeAssistant) -> None:
    """Ensure the coordinator and sensor descriptions use actual HA classes."""
    assert issubclass(SauronCoordinator, DataUpdateCoordinator)
    assert issubclass(SauronSensor, SensorEntity)
    assert METER_SENSORS
    assert all(isinstance(sensor, SensorEntityDescription) for sensor in METER_SENSORS)

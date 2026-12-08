"""Integration regression tests using real Home Assistant."""

from homeassistant import config_entries, loader
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from custom_components.sauron.const import DOMAIN
from custom_components.sauron.coordinator import SauronCoordinator


async def test_user_flow(hass: HomeAssistant) -> None:
    """Load the real integration and display its initial configuration form."""
    # Discover and load the actual platform explicitly. The pytest HA fixture
    # already supplies installed dependencies; its repeated integration lookup
    # during requirements processing can mistake a cached Integration for a Future.
    integration = (await loader.async_get_custom_components(hass))[DOMAIN]
    assert integration.pkg_path == f"custom_components.{DOMAIN}"
    assert integration.config_flow
    platform = await integration.async_get_platform("config_flow")
    assert config_entries.HANDLERS[DOMAIN] is platform.SauronConfigFlow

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
    # HA's FrozenOrThawed metaclass can return a generated dataclass.
    expected_type = type(SensorEntityDescription(key="compatibility_probe"))
    for sensor in METER_SENSORS:
        assert isinstance(sensor, expected_type)
        assert sensor.key

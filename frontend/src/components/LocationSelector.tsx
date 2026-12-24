import React, { useState, useMemo, useEffect } from "react";
import Select, { StylesConfig } from "react-select";
import { MapPin } from "lucide-react";
import worldData from "../data/worldLocations.json";

interface Option {
  value: string;
  label: string;
}

interface DistrictNode {
  name: string;
  lat?: number;
  lng?: number;
  markets: string[];
}

interface WorldLocationData {
  countries: Array<{
    name: string;
    states: Array<{
      name: string;
      districts: DistrictNode[];
    }>;
  }>;
}

interface LocationPayload {
  country: string;
  state: string;
  district: string;
  market: string;
  lat?: number;
  lng?: number;
}

interface LocationSelectorProps {
  onLocationChange: (location: LocationPayload) => void;
  currentLocation?: LocationPayload;
  isDarkMode?: boolean;
  idPrefix?: string;
}

const buildSelectStyles = (isDarkMode: boolean): StylesConfig<Option, false> => ({
  container: (provided) => ({
    ...provided,
    width: "100%",
    minWidth: 0,
    maxWidth: "100%",
  }),
  control: (provided, state) => ({
    ...provided,
    backgroundColor: isDarkMode ? "rgba(15, 23, 42, 0.75)" : "#f8fafc",
    borderColor: state.isFocused ? "#10b981" : isDarkMode ? "rgba(255, 255, 255, 0.1)" : "#e2e8f0",
    borderRadius: "0.75rem",
    padding: "1px",
    minHeight: "34px",
    minWidth: 0,
    width: "100%",
    maxWidth: "100%",
    boxShadow: "none",
    "&:hover": {
      borderColor: "#10b981",
    },
  }),
  valueContainer: (provided) => ({
    ...provided,
    padding: "0 8px",
    minWidth: 0,
    overflow: "hidden",
  }),
  menu: (provided) => ({
    ...provided,
    backgroundColor: isDarkMode ? "#0f172a" : "#ffffff",
    borderRadius: "0.75rem",
    border: isDarkMode ? "1px solid rgba(255, 255, 255, 0.1)" : "1px solid #e2e8f0",
    zIndex: 100,
    width: "100%",
    maxWidth: "100%",
    overflow: "hidden",
    boxShadow: "0 20px 40px -12px rgba(0, 0, 0, 0.35)",
  }),
  option: (provided, state) => ({
    ...provided,
    backgroundColor: state.isSelected
      ? "#059669"
      : state.isFocused
      ? "rgba(16, 185, 129, 0.12)"
      : "transparent",
    color: state.isSelected ? "white" : isDarkMode ? "#e2e8f0" : "#1e293b",
    padding: "8px 12px",
    fontSize: "0.75rem",
    cursor: "pointer",
    wordBreak: "break-word",
  }),
  singleValue: (provided) => ({
    ...provided,
    color: isDarkMode ? "#f8fafc" : "#0f172a",
    fontSize: "0.75rem",
    fontWeight: "600",
    maxWidth: "100%",
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap",
  }),
  placeholder: (provided) => ({
    ...provided,
    color: "#64748b",
    fontSize: "0.75rem",
  }),
  input: (provided) => ({
    ...provided,
    color: isDarkMode ? "#f8fafc" : "#0f172a",
    fontSize: "0.75rem",
  }),
  indicatorSeparator: () => ({ display: "none" }),
  dropdownIndicator: (provided) => ({
    ...provided,
    padding: "4px",
  }),
  menuList: (provided) => ({
    ...provided,
    maxHeight: "190px",
  }),
});

const LocationSelector: React.FC<LocationSelectorProps> = ({
  onLocationChange,
  currentLocation,
  isDarkMode = true,
  idPrefix = "location",
}) => {
  const [selectedCountry, setSelectedCountry] = useState<Option | null>(
    currentLocation?.country ? { value: currentLocation.country, label: currentLocation.country } : null
  );
  const [selectedState, setSelectedState] = useState<Option | null>(
    currentLocation?.state ? { value: currentLocation.state, label: currentLocation.state } : null
  );
  const [selectedDistrict, setSelectedDistrict] = useState<Option | null>(
    currentLocation?.district ? { value: currentLocation.district, label: currentLocation.district } : null
  );
  const [selectedMarket, setSelectedMarket] = useState<Option | null>(
    currentLocation?.market ? { value: currentLocation.market, label: currentLocation.market } : null
  );

  // Sync from external updates (auto-detect or map click) without emitting back
  useEffect(() => {
    if (!currentLocation) return;
    if (currentLocation.country) {
      setSelectedCountry({ value: currentLocation.country, label: currentLocation.country });
    }
    if (currentLocation.state) {
      setSelectedState({ value: currentLocation.state, label: currentLocation.state });
    }
    if (currentLocation.district) {
      setSelectedDistrict({ value: currentLocation.district, label: currentLocation.district });
    }
    if (currentLocation.market) {
      setSelectedMarket({ value: currentLocation.market, label: currentLocation.market });
    }
  }, [currentLocation?.country, currentLocation?.state, currentLocation?.district, currentLocation?.market]);

  const data = worldData as WorldLocationData;

  const countryOptions = useMemo(
    () => data.countries.map((c) => ({ value: c.name, label: c.name })),
    [data]
  );

  const stateOptions = useMemo(() => {
    if (!selectedCountry) return [];
    const country = data.countries.find((c) => c.name === selectedCountry.value);
    return country ? country.states.map((s) => ({ value: s.name, label: s.name })) : [];
  }, [data, selectedCountry]);

  const districtNodes = useMemo(() => {
    if (!selectedCountry || !selectedState) return [];
    const country = data.countries.find((c) => c.name === selectedCountry.value);
    const state = country?.states.find((s) => s.name === selectedState.value);
    return state ? state.districts : [];
  }, [data, selectedCountry, selectedState]);

  const districtOptions = useMemo(
    () => districtNodes.map((d) => ({ value: d.name, label: d.name })),
    [districtNodes]
  );

  const marketOptions = useMemo(() => {
    if (!selectedDistrict) return [];
    const dist = districtNodes.find((d) => d.name === selectedDistrict.value);
    return dist ? dist.markets.map((m) => ({ value: m, label: m })) : [];
  }, [districtNodes, selectedDistrict]);

  const handleCountryChange = (option: Option | null) => {
    if (!option) return;
    const countryObj = data.countries.find((c) => c.name === option.value);
    const firstState = countryObj?.states[0];
    const firstDist = firstState?.districts[0];
    const firstMarket = firstDist?.markets[0] || "Central Market";

    setSelectedCountry(option);
    setSelectedState(firstState ? { value: firstState.name, label: firstState.name } : null);
    setSelectedDistrict(firstDist ? { value: firstDist.name, label: firstDist.name } : null);
    setSelectedMarket({ value: firstMarket, label: firstMarket });

    onLocationChange({
      country: option.value,
      state: firstState?.name || "",
      district: firstDist?.name || "",
      market: firstMarket,
      lat: firstDist?.lat,
      lng: firstDist?.lng,
    });
  };

  const handleStateChange = (option: Option | null) => {
    if (!option || !selectedCountry) return;
    const countryObj = data.countries.find((c) => c.name === selectedCountry.value);
    const stateObj = countryObj?.states.find((s) => s.name === option.value);
    const firstDist = stateObj?.districts[0];
    const firstMarket = firstDist?.markets[0] || "Central Market";

    setSelectedState(option);
    setSelectedDistrict(firstDist ? { value: firstDist.name, label: firstDist.name } : null);
    setSelectedMarket({ value: firstMarket, label: firstMarket });

    onLocationChange({
      country: selectedCountry.value,
      state: option.value,
      district: firstDist?.name || "",
      market: firstMarket,
      lat: firstDist?.lat,
      lng: firstDist?.lng,
    });
  };

  const handleDistrictChange = (option: Option | null) => {
    if (!option || !selectedCountry || !selectedState) return;
    const distObj = districtNodes.find((d) => d.name === option.value);
    const firstMarket = distObj?.markets[0] || "Central Market";

    setSelectedDistrict(option);
    setSelectedMarket({ value: firstMarket, label: firstMarket });

    onLocationChange({
      country: selectedCountry.value,
      state: selectedState.value,
      district: option.value,
      market: firstMarket,
      lat: distObj?.lat,
      lng: distObj?.lng,
    });
  };

  const handleMarketChange = (option: Option | null) => {
    if (!option || !selectedCountry || !selectedState || !selectedDistrict) return;
    const distObj = districtNodes.find((d) => d.name === selectedDistrict.value);
    setSelectedMarket(option);

    onLocationChange({
      country: selectedCountry.value,
      state: selectedState.value,
      district: selectedDistrict.value,
      market: option.value,
      lat: distObj?.lat,
      lng: distObj?.lng,
    });
  };

  const styles = useMemo(() => buildSelectStyles(isDarkMode), [isDarkMode]);

  return (
    <div className="flex flex-col gap-3 min-w-0 w-full max-w-full">
      <div className="space-y-1 min-w-0 max-w-full">
        <label
          htmlFor={`${idPrefix}-country-select`}
          className="flex items-center gap-1.5 text-emerald-500 text-[9px] font-black uppercase tracking-wider ml-1"
        >
          <MapPin size={10} /> Country
        </label>
        <Select
          inputId={`${idPrefix}-country-select`}
          name={`${idPrefix}_country`}
          aria-label="Country"
          options={countryOptions}
          value={selectedCountry}
          onChange={handleCountryChange}
          styles={styles}
          placeholder="Select Country"
          isSearchable
        />
      </div>

      <div className="space-y-1 min-w-0 max-w-full">
        <label
          htmlFor={`${idPrefix}-state-select`}
          className="text-emerald-500 text-[9px] font-black uppercase tracking-wider ml-1"
        >
          State / Province
        </label>
        <Select
          inputId={`${idPrefix}-state-select`}
          name={`${idPrefix}_state`}
          aria-label="State or Province"
          options={stateOptions}
          value={selectedState}
          onChange={handleStateChange}
          styles={styles}
          placeholder="Select State"
          isDisabled={!selectedCountry || stateOptions.length === 0}
          isSearchable
        />
      </div>

      <div className="space-y-1 min-w-0 max-w-full">
        <label
          htmlFor={`${idPrefix}-district-select`}
          className="text-emerald-500 text-[9px] font-black uppercase tracking-wider ml-1"
        >
          District / City
        </label>
        <Select
          inputId={`${idPrefix}-district-select`}
          name={`${idPrefix}_district`}
          aria-label="District or City"
          options={districtOptions}
          value={selectedDistrict}
          onChange={handleDistrictChange}
          styles={styles}
          placeholder="Select District"
          isDisabled={!selectedState || districtOptions.length === 0}
          isSearchable
        />
      </div>

      <div className="space-y-1 min-w-0 max-w-full">
        <label
          htmlFor={`${idPrefix}-market-select`}
          className="text-emerald-500 text-[9px] font-black uppercase tracking-wider ml-1"
        >
          Market Center
        </label>
        <Select
          inputId={`${idPrefix}-market-select`}
          name={`${idPrefix}_market`}
          aria-label="Market Center"
          options={marketOptions}
          value={selectedMarket}
          onChange={handleMarketChange}
          styles={styles}
          placeholder="Select Market"
          isDisabled={!selectedDistrict || marketOptions.length === 0}
          isSearchable
        />
      </div>
    </div>
  );
};

export default LocationSelector;

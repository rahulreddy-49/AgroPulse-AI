import React, { useState, useMemo, useEffect } from "react";
import Select, { StylesConfig } from "react-select";
import { MapPin } from "lucide-react";

// Data import
import worldData from "../data/worldLocations.json";

interface Option {
  value: string;
  label: string;
}

interface WorldLocationData {
  countries: Array<{
    name: string;
    states: Array<{
      name: string;
      districts: Array<{
        name: string;
        markets: string[];
      }>;
    }>;
  }>;
}

interface LocationSelectorProps {
  onLocationChange: (location: { country: string; state: string; district: string; market: string }) => void;
  currentLocation?: { country: string; state: string; district: string; market: string };
}

const customStyles: StylesConfig<Option, false> = {
  control: (provided, state) => ({
    ...provided,
    backgroundColor: "rgba(0, 0, 0, 0.4)",
    borderColor: state.isFocused ? "#10b981" : "rgba(255, 255, 255, 0.1)",
    borderRadius: "0.75rem",
    padding: "1px",
    minHeight: "32px",
    boxShadow: "none",
    "&:hover": {
      borderColor: "rgba(255, 255, 255, 0.2)",
    },
  }),
  valueContainer: (provided) => ({
    ...provided,
    padding: "0 8px",
  }),
  menu: (provided) => ({
    ...provided,
    backgroundColor: "#1a1a1a",
    borderRadius: "0.75rem",
    border: "1px solid rgba(255, 255, 255, 0.1)",
    zIndex: 100, 
    overflow: "hidden",
    boxShadow: "0 25px 50px -12px rgba(0, 0, 0, 0.5)",
  }),
  option: (provided, state) => ({
    ...provided,
    backgroundColor: state.isSelected 
      ? "#059669" 
      : state.isFocused 
        ? "rgba(16, 185, 129, 0.1)" 
        : "transparent",
    color: state.isSelected ? "white" : "#e2e8f0",
    padding: "8px 12px",
    fontSize: "0.75rem",
    cursor: "pointer",
    "&:active": {
      backgroundColor: "#059669",
    },
  }),
  singleValue: (provided) => ({
    ...provided,
    color: "white",
    fontSize: "0.75rem",
    fontWeight: "600",
  }),
  placeholder: (provided) => ({
    ...provided,
    color: "#475569",
    fontSize: "0.75rem",
  }),
  input: (provided) => ({
    ...provided,
    color: "white",
    fontSize: "0.75rem",
  }),
  indicatorsContainer: (provided) => ({
    ...provided,
    color: "#64748b",
  }),
  indicatorSeparator: () => ({ display: 'none' }),
  dropdownIndicator: (provided) => ({
    ...provided,
    padding: "4px",
  }),
  menuList: (provided) => ({
    ...provided,
    maxHeight: "200px",
  }),
};

const LocationSelector: React.FC<LocationSelectorProps> = ({ onLocationChange, currentLocation }) => {
  const [selectedCountry, setSelectedCountry] = useState<Option | null>(null);
  const [selectedState, setSelectedState] = useState<Option | null>(null);
  const [selectedDistrict, setSelectedDistrict] = useState<Option | null>(null);
  const [selectedMarket, setSelectedMarket] = useState<Option | null>(null);

  // Sync with external location (e.g. from Map or Auto-detect)
  useEffect(() => {
    if (currentLocation) {
        if (currentLocation.country && (!selectedCountry || selectedCountry.value !== currentLocation.country)) {
            setSelectedCountry({ value: currentLocation.country, label: currentLocation.country });
            // Do not reset others here to avoid wiping out the rest of the object
        }
        if (currentLocation.state && (!selectedState || selectedState.value !== currentLocation.state)) {
            setSelectedState({ value: currentLocation.state, label: currentLocation.state });
        }
        if (currentLocation.district && (!selectedDistrict || selectedDistrict.value !== currentLocation.district)) {
            setSelectedDistrict({ value: currentLocation.district, label: currentLocation.district });
        }
        if (currentLocation.market && (!selectedMarket || selectedMarket.value !== currentLocation.market)) {
            setSelectedMarket({ value: currentLocation.market, label: currentLocation.market });
        }
    }
  }, [currentLocation?.country, currentLocation?.state, currentLocation?.district, currentLocation?.market]);

  // Derive options
  const countryOptions = useMemo(() => {
    return (worldData as WorldLocationData).countries.map(c => ({ value: c.name, label: c.name }));
  }, []);

  const stateOptions = useMemo(() => {
    if (!selectedCountry) return [];
    const country = (worldData as WorldLocationData).countries.find(c => c.name === selectedCountry.value);
    if (!country) return [];
    return country.states.map(s => ({ value: s.name, label: s.name }));
  }, [selectedCountry]);

  const districtOptions = useMemo(() => {
    if (!selectedCountry || !selectedState) return [];
    const country = (worldData as WorldLocationData).countries.find(c => c.name === selectedCountry.value);
    const state = country?.states?.find(s => s.name === selectedState.value);
    if (!state) return [];
    return state.districts.map(d => ({ value: d.name, label: d.name }));
  }, [selectedCountry, selectedState]);

  const marketOptions = useMemo(() => {
    if (!selectedCountry || !selectedState || !selectedDistrict) return [];
    const country = (worldData as WorldLocationData).countries.find(c => c.name === selectedCountry.value);
    const state = country?.states?.find(s => s.name === selectedState.value);
    const district = state?.districts?.find(d => d.name === selectedDistrict.value);
    if (!district) return [];
    return district.markets.map(m => ({ value: m, label: m }));
  }, [selectedCountry, selectedState, selectedDistrict]);

  const handleCountryChange = (option: Option | null) => {
    setSelectedCountry(option);
    setSelectedState(null);
    setSelectedDistrict(null);
    setSelectedMarket(null);
  };

  const handleStateChange = (option: Option | null) => {
    setSelectedState(option);
    setSelectedDistrict(null);
    setSelectedMarket(null);
  };

  const handleDistrictChange = (option: Option | null) => {
    setSelectedDistrict(option);
    setSelectedMarket(null);
  };

  const handleMarketChange = (option: Option | null) => {
    setSelectedMarket(option);
  };

  useEffect(() => {
    onLocationChange({
      country: selectedCountry?.label || "",
      state: selectedState?.label || "",
      district: selectedDistrict?.label || "",
      market: selectedMarket?.label || "",
    });
  }, [selectedCountry?.label, selectedState?.label, selectedDistrict?.label, selectedMarket?.label]);

  return (
    <div className="flex flex-col gap-3">
      <div className="space-y-1">
        <label className="flex items-center gap-2 text-emerald-400 text-[9px] font-black uppercase tracking-wider ml-1">
          <MapPin size={10} /> Country
        </label>
        <Select
          options={countryOptions}
          value={selectedCountry}
          onChange={handleCountryChange}
          styles={customStyles}
          placeholder="Select Country"
          isSearchable
          noOptionsMessage={() => "No country found"}
        />
      </div>

      <div className="space-y-1">
        <label className="text-emerald-400 text-[9px] font-black uppercase tracking-wider ml-1">
          State/Province
        </label>
        <Select
          options={stateOptions}
          value={selectedState}
          onChange={handleStateChange}
          styles={customStyles}
          placeholder={selectedCountry ? "Select State" : "Select Country first"}
          isDisabled={!selectedCountry || stateOptions.length === 0}
          isSearchable
          noOptionsMessage={() => "No states found"}
        />
      </div>

      <div className="space-y-1">
        <label className="text-emerald-400 text-[9px] font-black uppercase tracking-wider ml-1">
          District/County
        </label>
        <Select
          options={districtOptions}
          value={selectedDistrict}
          onChange={handleDistrictChange}
          styles={customStyles}
          placeholder={selectedState ? "Select District" : "Select State first"}
          isDisabled={!selectedState || districtOptions.length === 0}
          isSearchable
          noOptionsMessage={() => "No districts found"}
        />
      </div>

      <div className="space-y-1">
        <label className="text-emerald-400 text-[9px] font-black uppercase tracking-wider ml-1">
          Market Center
        </label>
        <Select
          options={marketOptions}
          value={selectedMarket}
          onChange={handleMarketChange}
          styles={customStyles}
          placeholder={selectedDistrict ? "Select Market" : "Select District first"}
          isDisabled={!selectedDistrict || marketOptions.length === 0}
          isSearchable
          noOptionsMessage={() => "No markets found"}
        />
      </div>
    </div>
  );
};

export default LocationSelector;

import axios from 'axios';

const COUNTRIES_API = 'https://restcountries.com/v3.1/all';
const COUNTRIESNOW_API = 'https://countriesnow.space/api/v0.1/countries';

export interface LocationOption {
  label: string;
  value: string;
}

export const getCountries = async (): Promise<LocationOption[]> => {
  try {
    const response = await axios.get(COUNTRIES_API);
    return response.data
      .map((country: any) => ({
        label: country.name.common,
        value: country.name.common, // Using common name for easier matching with countriesnow
        code: country.cca2
      }))
      .sort((a: any, b: any) => a.label.localeCompare(b.label));
  } catch (error) {
    console.error("Error fetching countries:", error);
    return [];
  }
};

export const getStates = async (countryName: string): Promise<LocationOption[]> => {
  try {
    const response = await axios.post(`${COUNTRIESNOW_API}/states`, {
      country: countryName
    });
    if (response.data.error) return [];
    return response.data.data.states.map((state: any) => ({
      label: state.name,
      value: state.name
    }));
  } catch (error) {
    console.error(`Error fetching states for ${countryName}:`, error);
    return [];
  }
};

export const getCities = async (countryName: string, stateName: string): Promise<LocationOption[]> => {
  try {
    // countriesnow cities endpoint can take country and state
    const response = await axios.post(`${COUNTRIESNOW_API}/state/cities`, {
      country: countryName,
      state: stateName
    });
    if (response.data.error) return [];
    return response.data.data.map((city: string) => ({
      label: city,
      value: city
    }));
  } catch (error) {
    console.error(`Error fetching cities for ${stateName}, ${countryName}:`, error);
    return [];
  }
};

import React, { useMemo } from 'react';
import Select, { StylesConfig } from 'react-select';
import cropsData from '../data/crops.json';

interface CropOption {
  value: string;
  label: string;
}

interface GroupedOption {
  label: string;
  options: CropOption[];
}

interface CropSelectorProps {
  selectedCrop: string;
  onChange: (crop: string) => void;
  isDarkMode: boolean;
}

const CropSelector: React.FC<CropSelectorProps> = ({ selectedCrop, onChange, isDarkMode }) => {
  const cropOptions: GroupedOption[] = useMemo(() => {
    return Object.entries(cropsData).map(([category, crops]) => ({
      label: category.replace(/_/g, ' ').toUpperCase(),
      options: crops.map((crop: string) => ({
        value: crop,
        label: crop,
      })),
    }));
  }, []);

  const customStyles: StylesConfig<CropOption, false, GroupedOption> = {
    control: (base) => ({
      ...base,
      backgroundColor: isDarkMode ? 'rgba(15, 23, 42, 0.8)' : 'rgba(255, 255, 255, 0.8)',
      borderColor: isDarkMode ? 'rgba(255, 255, 255, 0.1)' : 'rgba(0, 0, 0, 0.1)',
      borderRadius: '1rem',
      padding: '2px',
      fontSize: '0.75rem',
      fontWeight: 'bold',
      boxShadow: 'none',
      '&:hover': {
        borderColor: '#10b981',
      },
      backdropFilter: 'blur(8px)',
    }),
    menu: (base) => ({
      ...base,
      backgroundColor: isDarkMode ? '#0f172a' : '#ffffff',
      borderRadius: '1rem',
      overflow: 'hidden',
      border: isDarkMode ? '1px solid rgba(255, 255, 255, 0.1)' : '1px solid rgba(0, 0, 0, 0.1)',
      zIndex: 50,
    }),
    option: (base, { isFocused, isSelected }) => ({
      ...base,
      backgroundColor: isSelected 
        ? '#10b981' 
        : isFocused 
          ? (isDarkMode ? 'rgba(16, 185, 129, 0.1)' : 'rgba(16, 185, 129, 0.05)')
          : 'transparent',
      color: isSelected ? 'white' : (isDarkMode ? '#cbd5e1' : '#1e293b'),
      cursor: 'pointer',
      fontSize: '0.75rem',
      fontWeight: '600',
      '&:active': {
        backgroundColor: '#10b981',
      },
    }),
    groupHeading: (base) => ({
      ...base,
      fontSize: '0.65rem',
      fontWeight: '900',
      color: '#10b981',
      letterSpacing: '0.1em',
      padding: '10px 12px',
    }),
    singleValue: (base) => ({
      ...base,
      color: isDarkMode ? '#f8fafc' : '#1e293b',
    }),
    input: (base) => ({
      ...base,
      color: isDarkMode ? '#f8fafc' : '#1e293b',
    }),
    placeholder: (base) => ({
      ...base,
      color: isDarkMode ? '#64748b' : '#94a3b8',
    }),
  };

  const currentValue = useMemo(() => {
    for (const group of cropOptions) {
      const found = group.options.find(opt => opt.value === selectedCrop);
      if (found) return found;
    }
    return null;
  }, [cropOptions, selectedCrop]);

  return (
    <div className="w-full sm:w-64 min-w-0 max-w-full">
      <Select<CropOption, false, GroupedOption>
        options={cropOptions}
        value={currentValue}
        placeholder="Search crop..."
        onChange={(newValue) => newValue && onChange(newValue.value)}
        styles={customStyles}
        components={{
          IndicatorSeparator: () => null,
        }}
        isSearchable
      />
    </div>
  );
};

export default CropSelector;

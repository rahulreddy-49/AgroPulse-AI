import React, { useMemo } from 'react';
import Select, { StylesConfig } from 'react-select';
import cropsData from '../data/crops.json';

interface CropOption {
  value: string;
  label: string;
  verifiedDates?: number;
  verifiedObs?: number;
  hasBenchmark?: boolean;
}

interface GroupedOption {
  label: string;
  options: CropOption[];
}

interface CropSelectorProps {
  selectedCrop: string;
  onChange: (crop: string) => void;
  isDarkMode: boolean;
  verifiedCropStats?: Record<string, { obs: number; dates: number }>;
  benchmarkCropNames?: Set<string>;
  inputId?: string;
  name?: string;
  ariaLabel?: string;
}

const CropSelector: React.FC<CropSelectorProps> = ({
  selectedCrop,
  onChange,
  isDarkMode,
  verifiedCropStats,
  benchmarkCropNames,
  inputId = 'crop-selector-input',
  name = 'crop',
  ariaLabel = 'Select agricultural crop',
}) => {
  const cropOptions: GroupedOption[] = useMemo(() => {
    const groups: GroupedOption[] = [];
    const seenVerified = new Set<string>();
    const verifiedOpts: CropOption[] = [];

    if (verifiedCropStats) {
      Object.values(cropsData).forEach((crops) => {
        crops.forEach((crop: string) => {
          const stat = verifiedCropStats[crop.toLowerCase()];
          if (stat && stat.obs > 0 && !seenVerified.has(crop.toLowerCase())) {
            seenVerified.add(crop.toLowerCase());
            verifiedOpts.push({
              value: crop,
              label: crop,
              verifiedDates: stat.dates,
              verifiedObs: stat.obs,
              hasBenchmark: benchmarkCropNames?.has(crop.toLowerCase()),
            });
          }
        });
      });
      verifiedOpts.sort((a, b) => (b.verifiedObs || 0) - (a.verifiedObs || 0));
      if (verifiedOpts.length > 0) {
        groups.push({
          label: `VERIFIED INDIA AGMARKNET CROPS (${verifiedOpts.length})`,
          options: verifiedOpts,
        });
      }
    }

    Object.entries(cropsData).forEach(([category, crops]) => {
      groups.push({
        label: category.replace(/_/g, ' ').toUpperCase(),
        options: crops.map((crop: string) => {
          const stat = verifiedCropStats?.[crop.toLowerCase()];
          return {
            value: crop,
            label: crop,
            verifiedDates: stat?.dates,
            verifiedObs: stat?.obs,
            hasBenchmark: benchmarkCropNames?.has(crop.toLowerCase()),
          };
        }),
      });
    });
    return groups;
  }, [verifiedCropStats, benchmarkCropNames]);

  const formatOptionLabel = (opt: CropOption) => (
    <div className="flex items-center justify-between gap-2 min-w-0">
      <span className="truncate">{opt.label}</span>
      {opt.verifiedObs ? (
        <span className="text-[10px] font-black px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 shrink-0">
          {opt.verifiedDates || opt.verifiedObs}d
        </span>
      ) : opt.hasBenchmark ? (
        <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-700 dark:text-sky-300 shrink-0">
          Global
        </span>
      ) : null}
    </div>
  );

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
        inputId={inputId}
        name={name}
        aria-label={ariaLabel}
        options={cropOptions}
        value={currentValue}
        placeholder="Search crop..."
        formatOptionLabel={formatOptionLabel}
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

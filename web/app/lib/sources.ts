// What each register is and how it must be credited. Mirrors "Licence and attribution" in
// the README; keep the two in step.
export const SOURCES: Record<
  string,
  { name: string; url: string; credit: string; licence: string; licenceUrl: string }
> = {
  tec: {
    name: "NESO TEC Register",
    url: "https://www.neso.energy/data-portal/transmission-entry-capacity-tec-register",
    credit:
      "Contains data from the National Energy System Operator (NESO), published under the NESO Open Data Licence",
    licence: "NESO Open Data Licence",
    licenceUrl: "https://www.neso.energy/data-portal/neso-open-licence",
  },
  embedded: {
    name: "NESO Embedded Register",
    url: "https://www.neso.energy/data-portal/embedded-register",
    credit:
      "Contains data from the National Energy System Operator (NESO), published under the NESO Open Data Licence",
    licence: "NESO Open Data Licence",
    licenceUrl: "https://www.neso.energy/data-portal/neso-open-licence",
  },
  ssen: {
    name: "SSEN Distribution Embedded Capacity Register",
    url: "https://data.ssen.co.uk/dataset/655eb750-7b3f-4c55-93b6-9bc4c26a57ab",
    credit: "Contains data from SSEN Distribution, licensed under CC BY 4.0",
    licence: "CC BY 4.0",
    licenceUrl: "https://creativecommons.org/licenses/by/4.0/",
  },
  npg: {
    name: "Northern Powergrid Embedded Capacity Register",
    url: "https://northernpowergrid.opendatasoft.com/explore/dataset/embedded-capacity-register/",
    credit:
      "Supported by Northern Powergrid Open Data. Contains OS data © Crown copyright and database right. Office for National Statistics licensed under the Open Government Licence v.3.0",
    licence: "Northern Powergrid Open Data Licence",
    licenceUrl: "https://northernpowergrid.opendatasoft.com/p/opendatalicence/",
  },
  ukpn: {
    name: "UK Power Networks Embedded Capacity Register",
    url: "https://ukpowernetworks.opendatasoft.com/explore/dataset/ukpn-embedded-capacity-register/",
    credit:
      "Contains data from UK Power Networks, licensed under CC BY 4.0. Contains OS data © Crown copyright and database right. Office for National Statistics licensed under the Open Government Licence v.3.0",
    licence: "CC BY 4.0",
    licenceUrl: "https://creativecommons.org/licenses/by/4.0/",
  },
  spen: {
    name: "SP Energy Networks Embedded Capacity Register",
    url: "https://spenergynetworks.opendatasoft.com/explore/dataset/embedded-capacity-register/",
    credit: "Contains data from SP Energy Networks, licensed under CC BY 4.0",
    licence: "CC BY 4.0",
    licenceUrl: "https://creativecommons.org/licenses/by/4.0/",
  },
  enwl: {
    name: "SP Electricity North West Embedded Capacity Register",
    url: "https://electricitynorthwest.opendatasoft.com/explore/dataset/enwl-embedded-capacity-register-2-1mw-and-above/",
    credit: "Contains data from SP Electricity North West, licensed under CC BY 4.0",
    licence: "CC BY 4.0",
    licenceUrl: "https://creativecommons.org/licenses/by/4.0/",
  },
  repd: {
    name: "Renewable Energy Planning Database (REPD)",
    url: "https://www.gov.uk/government/publications/renewable-energy-planning-database-quarterly-extract",
    credit:
      "Contains public sector information licensed under the Open Government Licence v3.0 (Renewable Energy Planning Database, Department for Energy Security and Net Zero)",
    licence: "Open Government Licence v3.0",
    licenceUrl:
      "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
  },
};

// The map's shapes: NESO's DNO licence areas, simplified by web/scripts/areas.py
export const BOUNDARIES = {
  name: "NESO GIS Boundaries for GB DNO License Areas",
  url: "https://www.neso.energy/data-portal/gis-boundaries-gb-dno-license-areas",
  credit:
    "Map boundaries supported by National Energy SO Open Data, under the NESO Open Data Licence",
};

// The regional registers Gridline doesn't hold yet, so totals for their areas are partial
export const MISSING = [
  { name: "National Grid Electricity Distribution (NGED)", area: "the Midlands, South Wales and the South West" },
];

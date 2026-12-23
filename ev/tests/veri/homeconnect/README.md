# Home Connect test profile (synthetic)

`ORNEK01_DeviceDescription.xml` and `ORNEK01_FeatureMapping.xml` describe a
made-up coffee machine, model `ORNEK01` ("ornek" means "example"). They were
written by hand for this project. They are not a manufacturer's files and
are covered by the repository's MIT licence.

A real Home Connect appliance ships two such files inside the profile zip
that `homeconnect-profile-downloader` saves. The driver
(`ev/homeconnect_yerel/profil.py`) reads them to learn the appliance's
programs, options and value ranges. These two files follow the same layout
so the driver, the tests and the demo can run without a real profile.

What they contain:

- The UID numbers and key names the driver depends on, for example
  `BSH.Common.Setting.PowerState` = UID 539 or
  `ConsumerProducts.CoffeeMaker.Program.Beverage.Espresso` = UID 8209.
  These identify the protocol's features; the driver cannot work without
  them.
- 35 drink programs, 4 favourite slots, 5 cleaning programs, and the
  statuses, settings, events, commands and options the tests and the demo
  read.
- Value ranges and defaults chosen for this project. The ones the tests
  rely on (Espresso, Coffee, Cappuccino, Americano, Dead eye) match
  `SAHTE_PROGRAMLAR` in `ev/tests/hc_sahte.py`, the fake machine the tests
  talk to. Keep the two in step when you change either.
- A few deliberate edge cases the parser must handle:
  - an `xi:include` whose fallback holds an `<error>` element;
  - an enumeration (`1017`) that exists only as `subsetOf` another one;
  - a PowerState enumeration with a member (`Off`) that the device list
    leaves out;
  - a program default outside its enumeration (EspressoDoppio BeanAmount
    100);
  - programs named `Program.Beverage.*` inside the CoffeeWorld group;
  - cleaning programs with `execution="none"`.

Who loads them: `ev/tests/hc_sahte.py` (`PROFIL_DD`, `PROFIL_FM`,
`profil_zip`) for the tests, and `ev/panel_demo.py` for the demo's coffee
machine. Counts asserted in `ev/tests/test_hc_yerel_profil.py` and
`ev/tests/test_kahve_dokum.py` change when you add or remove entries.

# UMMA entity register

16 entities from the standalone package. The last two are new standalone equivalents of existing display calculations. IDs shown assume a fresh entity registry; existing renamed/duplicate entities can differ.

| Entity ID | Integration | Meaning |
| --- | --- | --- |
| `sensor.umma_published_timetable` | REST | Annual published timetable in `days`; state = last successful check |
| `sensor.umma_iqamah_schedule` | REST | Fixed, offset, dated iqamah rules and Jummah sessions |
| `sensor.umma_fajr_adhan` | Template | Fajr Adhan — today in Melbourne |
| `sensor.umma_fajr_iqamah` | Template | Fajr Iqamah — today in Melbourne |
| `sensor.umma_dhuhr_adhan` | Template | Dhuhr Adhan — today in Melbourne |
| `sensor.umma_dhuhr_iqamah` | Template | Dhuhr Iqamah — today in Melbourne |
| `sensor.umma_asr_adhan` | Template | Asr Adhan — today in Melbourne |
| `sensor.umma_asr_iqamah` | Template | Asr Iqamah — today in Melbourne |
| `sensor.umma_maghrib_adhan` | Template | Maghrib Adhan — today in Melbourne |
| `sensor.umma_maghrib_iqamah` | Template | Maghrib Iqamah — today in Melbourne |
| `sensor.umma_isha_adhan` | Template | Isha Adhan — today in Melbourne |
| `sensor.umma_isha_iqamah` | Template | Isha Iqamah — today in Melbourne |
| `sensor.umma_jummah_session_1` | Template | Jummah Session 1 — upcoming Friday, including today if Friday |
| `sensor.umma_jummah_session_2` | Template | Jummah Session 2 — upcoming Friday, including today if Friday |
| `sensor.umma_next_adhan` | Template | Next Adhan — next adhan timestamp; `prayer` attribute names it |
| `sensor.umma_next_salah` | Template | Next Salah — next congregation timestamp; `prayer` attribute names it |

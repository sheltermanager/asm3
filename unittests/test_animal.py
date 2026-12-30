
import unittest
from unittests import base
import asm3.animal
import asm3.utils
import asm3.lookups
import asm3.movement
import asm3.al
import datetime

class TestAnimal(unittest.TestCase):
   
    nid = 0

    def setUp(self):
        self.lid = asm3.lookups.insert_lookup(base.get_dbo(), "test", "internallocation", "Location 1", "")
        self.lid2 = asm3.lookups.insert_lookup(base.get_dbo(), "test", "internallocation", "Location 2", "")
        data = {
            "animalname": "Testio",
            "estimatedage": "1",
            "animaltype": "1",
            "entryreason": "1",
            "species": "1",
            "internallocation": str(self.lid),
            "unit": "Unit 1",
            "datebroughtin": "01/01/2025"
        }
        post = asm3.utils.PostedData(data, "en")
        self.nid, self.code = asm3.animal.insert_animal_from_form(base.get_dbo(), post, "test")

    def tearDown(self):
        base.get_dbo().execute("DELETE FROM animallocation WHERE AnimalID = ?", [self.nid])
        base.get_dbo().execute("DELETE FROM adoption WHERE AnimalID = ?", [self.nid])
        asm3.animal.delete_animal(base.get_dbo(), "test", self.nid)
        asm3.lookups.delete_lookup(base.get_dbo(), "test", "internallocation", self.lid)
        asm3.lookups.delete_lookup(base.get_dbo(), "test", "internallocation", self.lid2)
    
    def test_update_animallocation(self):
        def get_animallocation_rows(dbo, animalid):
            return dbo.query("SELECT * FROM animallocation WHERE AnimalID = ?", [animalid])
        def print_animallocation_rows(evname, rows):
            return # uncomment this for debug info about the animallocation rows when running tests
            print(evname)
            print("====================\n")
            for row in rows:
                print(str(row))
            print()
        
        dbo = base.get_dbo()
        animallocationrows = get_animallocation_rows(dbo, self.nid)
        print_animallocation_rows("Before any changes (1)", animallocationrows)
        self.assertEqual(1, len(animallocationrows)) # Expect a single row representing the animal entering the shelter
        
        # Move animal internally
        arv = dbo.first_row(dbo.query("SELECT RecordVersion FROM animal WHERE ID = ?", (self.nid,))).RECORDVERSION
        data = {
            "id": str(self.nid),
            "animalname": "Testio",
            "sheltercode": self.code,
            "dateofbirth": "01/01/2020",
            "datebroughtin": "01/01/2025",
            "animaltype": "1",
            "entryreason": "1",
            "species": "1",
            "internallocation": str(self.lid2),
            "unit": "Unit 2",
            "recordversion": str(arv)
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.animal.update_animal_from_form(dbo, post, "test")
        animallocationrows = get_animallocation_rows(dbo, self.nid)
        print_animallocation_rows("Move animal internally (2)", animallocationrows)
        self.assertEqual(2, len(animallocationrows))

        # Adopt out animal
        data = {
            "animal": str(self.nid),
            "person": "1",
            "movementdate": "02/02/2025",
            "type": "1"
        }
        post = asm3.utils.PostedData(data, "en")
        mid = asm3.movement.insert_movement_from_form(dbo, "test", post)
        animallocationrows = get_animallocation_rows(dbo, self.nid)
        print_animallocation_rows("Adopt out animal - removes internal movement (2)", animallocationrows)
        self.assertEqual(2, len(animallocationrows))

        # Return from adoption
        data = {
            "movementid": str(mid),
            "animal": str(self.nid),
            "person": "1",
            "movementdate": "02/02/2025",
            "type": "1",
            "returndate": "03/03/2025"
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.movement.update_movement_from_form(dbo, "test", post)
        animallocationrows = get_animallocation_rows(dbo, self.nid)
        print_animallocation_rows("Return from adoption (3)", animallocationrows)
        self.assertEqual(3, len(animallocationrows))

        # Delete adoption
        asm3.movement.delete_movement(dbo, "test", mid)
        animallocationrows = get_animallocation_rows(dbo, self.nid)
        print_animallocation_rows("Delete adoption (1)", animallocationrows)
        self.assertEqual(1, len(animallocationrows))

        # Kill animal
        arv = dbo.first_row(dbo.query("SELECT RecordVersion FROM animal WHERE ID = ?", (self.nid,))).RECORDVERSION
        data = {
            "id": str(self.nid),
            "animalname": "Testio",
            "sheltercode": self.code,
            "dateofbirth": "01/01/2020",
            "datebroughtin": "01/01/2025",
            "deceaseddate": "04/04/2025",
            "animaltype": "1",
            "entryreason": "1",
            "species": "1",
            "internallocation": str(self.lid2),
            "unit": "Unit 2",
            "recordversion": str(arv)
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.animal.update_animal_from_form(dbo, post, "test")
        animallocationrows = get_animallocation_rows(dbo, self.nid)
        print_animallocation_rows("Kill animal (2)", animallocationrows)
        self.assertEqual(2, len(animallocationrows))

        # Change deceased date
        arv = dbo.first_row(dbo.query("SELECT RecordVersion FROM animal WHERE ID = ?", (self.nid,))).RECORDVERSION
        data = {
            "id": str(self.nid),
            "animalname": "Testio",
            "sheltercode": self.code,
            "dateofbirth": "01/01/2020",
            "datebroughtin": "01/01/2025",
            "deceaseddate": "05/05/2025",
            "animaltype": "1",
            "entryreason": "1",
            "species": "1",
            "internallocation": str(self.lid2),
            "unit": "Unit 2",
            "recordversion": str(arv)
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.animal.update_animal_from_form(dbo, post, "test")
        animallocationrows = get_animallocation_rows(dbo, self.nid)
        print_animallocation_rows("Change deceased date (2)", animallocationrows)
        self.assertEqual(2, len(animallocationrows))

        # Remove deceased date
        arv = dbo.first_row(dbo.query("SELECT RecordVersion FROM animal WHERE ID = ?", (self.nid,))).RECORDVERSION
        data = {
            "id": str(self.nid),
            "animalname": "Testio",
            "sheltercode": self.code,
            "dateofbirth": "01/01/2020",
            "datebroughtin": "01/01/2025",
            "animaltype": "1",
            "entryreason": "1",
            "species": "1",
            "internallocation": str(self.lid2),
            "unit": "Unit 2",
            "recordversion": str(arv)
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.animal.update_animal_from_form(dbo, post, "test")
        animallocationrows = get_animallocation_rows(dbo, self.nid)
        print_animallocation_rows("Remove deceased date (1)", animallocationrows)
        self.assertEqual(1, len(animallocationrows))

    def _timeline(self):
        dbo = base.get_dbo()
        return asm3.animal.get_location_timeline(dbo, asm3.animal.get_animal(dbo, self.nid))

    def _timeline_move(self, date, fromid, toid):
        dbo = base.get_dbo()
        asm3.animal.insert_animallocation(dbo, "test", self.nid, "Testio", self.code, fromid, "Unit 1", toid, "Unit 1", date=date)
        dbo.execute("UPDATE animal SET ShelterLocation = ? WHERE ID = ?", [toid, self.nid])

    def _timeline_movement(self, mtype, date, returndate=None):
        dbo = base.get_dbo()
        mid = dbo.insert("adoption", { "AdoptionNumber": "T" + date.strftime("%Y%m%d"), "AnimalID": self.nid, "OwnerID": 0, "MovementType": mtype,
            "MovementDate": date, "ReturnDate": returndate, "ReturnedReasonID": 0, "IsTrial": 0, "IsPermanentFoster": 0 }, "test")
        asm3.animal.update_animal_status(dbo, self.nid)
        return mid

    def test_location_timeline_current(self):
        t = self._timeline()
        self.assertEqual(1, len(t))
        self.assertEqual("location", t[0]["TYPE"])
        self.assertEqual(self.lid, t[0]["LOCATIONID"])
        self.assertEqual("Unit 1", t[0]["UNIT"])
        self.assertTrue(t[0]["CURRENT"])
        self.assertFalse(t[0]["ESTIMATED"])
        self.assertIsNone(t[0]["ENDDATE"])

    def test_location_timeline_foster_and_exit(self):
        d = datetime.datetime
        self._timeline_move(d(2025, 1, 11, 10, 30), self.lid, self.lid2)
        self._timeline_movement(asm3.movement.FOSTER, d(2025, 1, 21), d(2025, 2, 20))
        self._timeline_movement(asm3.movement.ADOPTION, d(2025, 3, 2), d(2025, 3, 12))
        self._timeline_movement(asm3.movement.ADOPTION, d(2025, 3, 22))
        # Repeated rebuilds of the generated exit/return rows must not affect the timeline
        for i in range(3):
            asm3.animal.update_animallocation(base.get_dbo(), self.nid, "test")
            t = self._timeline()
            self.assertEqual(["location", "location", "movement", "location", "movement", "location", "movement"], [e["TYPE"] for e in t])
            self.assertEqual([10, 10, 30, 10, 10, 10, None], [e["DAYS"] for e in t])
            self.assertEqual(self.lid2, t[3]["LOCATIONID"])
            self.assertTrue(t[6]["FINAL"])
            self.assertFalse(t[6]["CURRENT"])

    def test_location_timeline_same_day_return(self):
        d = datetime.datetime
        self._timeline_movement(asm3.movement.FOSTER, d(2025, 1, 21), d(2025, 2, 20))
        self._timeline_move(d(2025, 2, 20, 14, 0), self.lid, self.lid2)
        t = self._timeline()
        self.assertEqual(["location", "movement", "location"], [e["TYPE"] for e in t])
        self.assertEqual(self.lid2, t[2]["LOCATIONID"])

    def test_location_timeline_open_foster_and_death(self):
        dbo = base.get_dbo()
        d = datetime.datetime
        self._timeline_movement(asm3.movement.FOSTER, d(2025, 1, 21))
        t = self._timeline()
        self.assertEqual("movement", t[-1]["TYPE"])
        self.assertTrue(t[-1]["CURRENT"])
        self.assertFalse(t[-1]["FINAL"])
        dbo.update("animal", self.nid, { "DeceasedDate": d(2025, 1, 31) }, "test")
        t = self._timeline()
        self.assertEqual(["location", "movement", "death"], [e["TYPE"] for e in t])
        self.assertEqual(10, t[1]["DAYS"])
        self.assertTrue(t[2]["FINAL"])

    def test_location_timeline_missing_history(self):
        dbo = base.get_dbo()
        dbo.execute("DELETE FROM animallocation WHERE AnimalID = ?", [self.nid])
        t = self._timeline()
        self.assertEqual(1, len(t))
        self.assertTrue(t[0]["ESTIMATED"])
        self.assertEqual(self.lid, t[0]["LOCATIONID"])
        self._timeline_move(datetime.datetime(2025, 1, 11), self.lid2, self.lid)
        t = self._timeline()
        self.assertEqual(self.lid2, t[0]["LOCATIONID"])
        self.assertTrue(t[0]["ESTIMATED"])
        self.assertFalse(t[1]["ESTIMATED"])

    def test_get_animal(self):
        self.assertIsNotNone(asm3.animal.get_animal(base.get_dbo(), self.nid))

    def test_get_animal_entries(self):
        asm3.animal.get_animal_entries(base.get_dbo(), self.nid)

    def test_insert_animal_entry(self):
        self.assertNotEqual(0, asm3.animal.insert_animal_entry(base.get_dbo(), "system", self.nid))
    
    def test_calc_shelter_code(self):
        asm3.configuration.cset(base.get_dbo(), "CodingFormat", "TYYYYNNNN")
        sheltercode = asm3.animal.calc_shelter_code(base.get_dbo(), 2, 1, 1, base.today())
        self.assertEqual(sheltercode[0][0:5], "D" + str(base.today().year))

        asm3.configuration.cset(base.get_dbo(), "CodingFormat", "SYYYYPPP")
        sheltercode = asm3.animal.calc_shelter_code(base.get_dbo(), 2, 1, 2, base.today())
        self.assertEqual(sheltercode[0][0:5], "C" + str(base.today().year))

        asm3.configuration.cset(base.get_dbo(), "CodingFormat", "UUUUUUUUUU")
        sheltercode = asm3.animal.calc_shelter_code(base.get_dbo(), 2, 1, 2, base.today())
        self.assertEqual(len(sheltercode[0]), 10)

        asm3.configuration.cset(base.get_dbo(), "CodingFormat", "XXXX")
        sheltercode = asm3.animal.calc_shelter_code(base.get_dbo(), 2, 1, 2, base.today())
        self.assertEqual(len(sheltercode[0]), 4)

    def test_get_animals_brief(self):
        asm3.animal.get_animals_brief([asm3.animal.get_animal(base.get_dbo(), self.nid),])

    def test_get_animal_find_simple(self):
        self.assertNotEqual(0, len(asm3.animal.get_animal_find_simple(base.get_dbo(), "Testio")))
        self.assertNotEqual(0, len(asm3.animal.get_animal_find_simple(base.get_dbo(), "Testio", brief=True)))

    def test_get_animal_find_advanced(self):
        self.assertNotEqual(0, len(asm3.animal.get_animal_find_advanced(base.get_dbo(), { "animalname": "Testio" })))

    def test_get_animals_flag(self):
        asm3.animal.get_animals_adoptable(base.get_dbo())
        asm3.animal.get_animals_long_term(base.get_dbo())
        asm3.animal.get_animals_never_vacc(base.get_dbo())
        asm3.animal.get_animals_no_rabies(base.get_dbo())
        asm3.animal.get_animals_not_for_adoption(base.get_dbo())
        asm3.animal.get_animals_not_microchipped(base.get_dbo())
        asm3.animal.get_animals_hold(base.get_dbo())
        asm3.animal.get_animals_hold_today(base.get_dbo())
        asm3.animal.get_animals_quarantine(base.get_dbo())
        asm3.animal.get_animals_recently_adopted(base.get_dbo())
        asm3.animal.get_animals_recently_deceased(base.get_dbo())
        asm3.animal.get_animals_recently_entered(base.get_dbo())

    def test_get_alerts(self):
        self.assertNotEqual(0, len(asm3.animal.get_alerts(base.get_dbo())))

    def test_get_stats(self):
        self.assertNotEqual(0, len(asm3.animal.get_stats(base.get_dbo())))

    def test_calc_fields(self):
        self.assertIsNotNone(asm3.animal.calc_time_on_shelter(base.get_dbo(), self.nid))
        self.assertIsNotNone(asm3.animal.calc_days_on_shelter(base.get_dbo(), self.nid))
        self.assertIsNotNone(asm3.animal.calc_age_group(base.get_dbo(), self.nid))
        self.assertIsNotNone(asm3.animal.calc_age(base.get_dbo(), self.nid))

    def test_get_fields(self):
        self.assertTrue(asm3.animal.get_is_on_shelter(base.get_dbo(), self.nid))
        self.assertTrue(asm3.animal.get_animal_id_and_bonds(base.get_dbo(), self.nid)[0] == self.nid)
        asm3.animal.get_comments(base.get_dbo(), self.nid)
        asm3.animal.get_date_of_birth(base.get_dbo(), self.nid)
        asm3.animal.get_days_on_shelter(base.get_dbo(), self.nid)
        asm3.animal.get_daily_boarding_cost(base.get_dbo(), self.nid)
        asm3.animal.get_deceased_date(base.get_dbo(), self.nid)
        asm3.animal.get_date_brought_in(base.get_dbo(), self.nid)
        asm3.animal.get_display_location(base.get_dbo(), self.nid)
        asm3.animal.get_display_location_noq(base.get_dbo(), self.nid)
        asm3.animal.get_code(base.get_dbo(), self.nid)
        asm3.animal.get_short_code(base.get_dbo(), self.nid)
        asm3.animal.get_shelter_code(base.get_dbo(), self.nid)
        asm3.animal.get_animal_name(base.get_dbo(), self.nid)
        asm3.animal.get_animal_namecode(base.get_dbo(), self.nid)
        self.assertNotEqual(0, len(asm3.animal.get_recent_changes(base.get_dbo())))
        self.assertNotEqual(0, len(asm3.animal.get_shelter_animals(base.get_dbo())))
        self.assertNotEqual(0, asm3.animal.get_number_animals_on_shelter_now(base.get_dbo()))
        self.assertTrue(asm3.animal.get_has_animals(base.get_dbo()))
        self.assertTrue(asm3.animal.get_has_animal_on_shelter(base.get_dbo()))
        asm3.animal.get_animals_owned_by(base.get_dbo(), 1)

    def test_get_animals_namecode(self):
        self.assertNotEqual(0, len(asm3.animal.get_animals_namecode(base.get_dbo())))
        self.assertNotEqual(0, len(asm3.animal.get_animals_on_shelter_namecode(base.get_dbo())))
        self.assertNotEqual(0, len(asm3.animal.get_animals_on_shelter_foster_namecode(base.get_dbo())))
        asm3.animal.get_animals_adoptable_namecode(base.get_dbo())

    def test_get_breedname(self):
        self.assertNotEqual(asm3.animal.get_breedname(base.get_dbo(), 1, 2).find("/"), -1)
        self.assertEqual(asm3.animal.get_breedname(base.get_dbo(), 1, 1).find("/"), -1)

    def test_get_costs(self):
        asm3.animal.get_costs(base.get_dbo(), self.nid)

    def test_get_cost_totals(self):
        self.assertNotEqual(0, len(asm3.animal.get_cost_totals(base.get_dbo(), self.nid)))

    def test_get_diets(self):
        asm3.animal.get_diets(base.get_dbo(), self.nid)

    def test_get_links(self):
        asm3.animal.get_links(base.get_dbo(), self.nid)

    def test_get_homelinks(self):
        asm3.animal.get_links_adoptable(base.get_dbo())
        asm3.animal.get_links_recently_adopted(base.get_dbo())
        asm3.animal.get_links_recently_fostered(base.get_dbo())
        asm3.animal.get_links_recently_changed(base.get_dbo())
        asm3.animal.get_links_recently_entered(base.get_dbo())
        asm3.animal.get_links_longest_on_shelter(base.get_dbo())

    def test_get_active_litters(self):
        litters = asm3.animal.get_active_litters(base.get_dbo())
        asm3.animal.get_litter_animals(base.get_dbo(), litters)
        asm3.animal.get_litter_mothers(base.get_dbo(), litters)
        asm3.animal.update_active_litters(base.get_dbo())

    def test_get_publish_history(self):
        asm3.animal.get_publish_history(base.get_dbo(), self.nid)

    def test_insert_publish_history(self):
        asm3.animal.insert_publish_history(base.get_dbo(), "unittest", self.nid, "fakeservice")

    def test_get_satellite_counts(self):
        self.assertNotEqual(0, len(asm3.animal.get_satellite_counts(base.get_dbo(), self.nid)))

    def test_get_random_name(self):
        self.assertNotEqual(asm3.animal.get_random_name(base.get_dbo()), "")

    def test_get_recent_with_name(self):
        self.assertNotEqual(0, len(asm3.animal.get_recent_with_name(base.get_dbo(), "Testio")))

    def test_get_shelterview_animals(self):
        self.assertNotEqual(0, len(asm3.animal.get_shelterview_animals(base.get_dbo())))

    def test_get_signed_requests(self):
        asm3.animal.get_signed_requests(base.get_dbo())

    def test_get_unsigned_requests(self):
        asm3.animal.get_unsigned_requests(base.get_dbo())

    def test_get_timeline(self):
        self.assertNotEqual(0, len(asm3.animal.get_timeline(base.get_dbo())))

    def test_get_units_with_availability(self):
        asm3.animal.get_units_with_availability(base.get_dbo(), 1);

    def test_update_animal_from_form(self):
        data = {
            "id": self.nid,
            "datebroughtin": base.today_display(),
            "dateofbirth": base.today_display(),
            "animalname": "Testio",
            "estimatedage": "1",
            "animaltype": "1",
            "entryreason": "1",
            "species": "1",
            "sheltercode": "ICHANGED",
            "recordversion": "-1"
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.animal.update_animal_from_form(base.get_dbo(), post, "test")

    def test_update_flags(self):
        asm3.animal.update_flags(base.get_dbo(), "test", self.nid, "courtesy")

    def test_update_animals_from_form(self):
        data = {
            "animals": str(self.nid),
            "litterid": "000",
            "animaltype": "1",
            "location": "1",
            "fee": "1000",
            "notforadoption": "0",
            "goodwithcats": "1",
            "goodwithdogs": "1",
            "goodwithkids": "1",
            "housetrained": "1",
            "movementtype": "-1"
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.animal.update_animals_from_form(base.get_dbo(), "test", post)

    def test_update_deceased_from_form(self):
        asm3.animal.update_deceased_from_form(base.get_dbo(), "test", asm3.utils.PostedData({ "animal": self.nid }, "en"))

    def test_update_location_unit(self):
        asm3.animal.update_location_unit(base.get_dbo(), "test", self.nid, 1)

    def test_clone_animal(self):
        nid = asm3.animal.clone_animal(base.get_dbo(), "test", self.nid)
        self.assertNotEqual(nid, 0)
        asm3.animal.delete_animal(base.get_dbo(), "test", nid)

    def test_clone_from_template(self):
        asm3.animal.clone_from_template(base.get_dbo(), "test", self.nid, base.today(), base.today(), 1, 1, 0)

    def test_merge_animal(self):
        cid = asm3.animal.clone_animal(base.get_dbo(), "test", self.nid)
        self.assertNotEqual(cid, 0)
        asm3.animal.merge_animal(base.get_dbo(), "test", self.nid, cid)

    def test_extra_ids(self):
        a = asm3.animal.get_animal(base.get_dbo(), self.nid)
        asm3.animal.set_extra_id(base.get_dbo(), "user", a, "test", "xxx")
        self.assertEqual("xxx", asm3.animal.get_extra_id(base.get_dbo(), a, "test"))

    def test_update_current_owner(self):
        asm3.animal.update_current_owner(base.get_dbo(), "test", self.nid)

    def test_update_daily_boarding_cost(self):
        asm3.animal.update_daily_boarding_cost(base.get_dbo(), "test", self.nid, 1500)

    def test_update_preferred_web_media_notes(self):
        asm3.animal.update_preferred_web_media_notes(base.get_dbo(), "test", self.nid, "test")

    def test_insert_diet_from_form(self):
        data = {
            "animalid": self.nid,
            "type": "1",
            "startdate": base.today_display()
        }
        post = asm3.utils.PostedData(data, "en")
        nid = asm3.animal.insert_diet_from_form(base.get_dbo(), "test", post)
        asm3.animal.delete_diet(base.get_dbo(), "test", nid)

    def test_update_diet_from_form(self):
        data = {
            "animalid": self.nid,
            "type": "1",
            "startdate": base.today_display()
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.animal.update_diet_from_form(base.get_dbo(), "test", post)

    def test_insert_cost_from_form(self):
        data = {
            "animalid": self.nid,
            "type": "1",
            "costdate": base.today_display(),
            "cost": "2000"
        }
        post = asm3.utils.PostedData(data, "en")
        nid = asm3.animal.insert_cost_from_form(base.get_dbo(), "test", post)
        asm3.animal.delete_cost(base.get_dbo(), "test", nid)

    def test_update_cost_from_form(self):
        data = {
            "animalid": self.nid,
            "type": "1",
            "costdate": base.today_display(),
            "cost": "2000"
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.animal.update_cost_from_form(base.get_dbo(), "test", post)

    def test_insert_litter_from_form(self):
        data = {
            "animal": self.nid,
            "species": "1",
            "startdate": base.today_display(),
            "litterref": "RUBBISH"
        }
        post = asm3.utils.PostedData(data, "en")
        nid = asm3.animal.insert_litter_from_form(base.get_dbo(), "test", post)
        asm3.animal.delete_litter(base.get_dbo(), "test", nid)

    def test_update_litter_from_form(self):
        data = {
            "animal": self.nid,
            "species": "1",
            "startdate": base.today_display(),
            "litterref": "RUBBISH"
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.animal.update_litter_from_form(base.get_dbo(), "test", post)

    def test_update_all_variable_animal_data(self):
        base.execute("DELETE FROM configuration WHERE ItemName LIKE 'VariableAnimalDataUpdated'")
        asm3.animal.update_all_variable_animal_data(base.get_dbo())

    def test_update_animal_figures_onshelter(self):
        dbo = base.get_dbo()
        currentdate = dbo.today()
        entrydate = datetime.datetime(2025, 1, 1)
        predicteddos = (currentdate - entrydate).days + 1
        reporteddos = dbo.query_int(
            "SELECT SUM(DaysOnShelter) FROM animalfiguresonshelter WHERE AnimalID = ?",
            (self.nid,)
        )
        
        # Animal with no movements or death
        self.assertEqual(predicteddos, reporteddos)

        deceaseddate = datetime.datetime(2026, 1, 1)
        dbo.update("animal", self.nid, {"DeceasedDate": deceaseddate})
        asm3.animal.update_animal_figures_onshelter(dbo, self.nid)
        predicteddos = (deceaseddate - entrydate).days + 1
        reporteddos = dbo.query_int(
            "SELECT SUM(DaysOnShelter) FROM animalfiguresonshelter WHERE AnimalID = ?",
            (self.nid,)
        )

        # Animal with deathdate and no movements
        self.assertEqual(predicteddos, reporteddos)

        dbo.update("animal", self.nid, {"DeceasedDate": None})
        data = {
            "animal": str(self.nid),
            "person": "1",
            "movementdate": "12/12/2025",
            "type": "1",
            "comments": "Created by unit test"
        }
        post = asm3.utils.PostedData(data, "en")
        mid = asm3.movement.insert_movement_from_form(dbo, "test", post)
        movementdate = datetime.datetime(2025, 12, 12)
        predicteddos = (movementdate - entrydate).days + 1
        reporteddos = dbo.query_int(
            "SELECT SUM(DaysOnShelter) FROM animalfiguresonshelter WHERE AnimalID = ?",
            (self.nid,)
        )

        # Animal with a single adoption movement
        self.assertEqual(predicteddos, reporteddos)

        movementdate = datetime.datetime(2025, 2, 2)
        returndate = datetime.datetime(2025, 3, 3)
        data = {
            "movementid": str(mid),
            "animal": str(self.nid),
            "person": "1",
            "movementdate": "02/02/2025",
            "type": "1",
            "returndate": "03/03/2025",
            "comments": "Created by unit test"
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.movement.update_movement_from_form(dbo, "test", post)
        preadoptiondays = (movementdate - entrydate).days + 1
        postadoptiondays = (currentdate - returndate).days + 1
        predicteddos = preadoptiondays + postadoptiondays
        reporteddos = dbo.query_int(
            "SELECT SUM(DaysOnShelter) FROM animalfiguresonshelter WHERE AnimalID = ?",
            (self.nid,)
        )

        # Animal with a single adoption movement with a return date
        self.assertEqual(predicteddos, reporteddos)

        data = {
            "animal": str(self.nid),
            "adoptionno": "utm2",
            "person": "1",
            "movementdate": "04/04/2025",
            "type": "1",
            "comments": "Created by unit test"
        }
        post = asm3.utils.PostedData(data, "en")
        mid2 = asm3.movement.insert_movement_from_form(dbo, "test", post)
        movement2date = datetime.datetime(2025, 4, 4)
        preadoptiondays = (movementdate - entrydate).days + 1
        postadoptiondays = (movement2date - returndate).days + 1
        predicteddos = preadoptiondays + postadoptiondays
        reporteddos = dbo.query_int(
            "SELECT SUM(DaysOnShelter) FROM animalfiguresonshelter WHERE AnimalID = ?",
            (self.nid,)
        )

        # Animal with an adoption with a return and second adoption with no return date
        self.assertEqual(predicteddos, reporteddos)

        return2date = datetime.datetime(2025, 6, 6)
        data = {
            "movementid": str(mid2),
            "animal": str(self.nid),
            "adoptionno": "utm2",
            "person": "1",
            "movementdate": "04/04/2025",
            "type": "1",
            "returndate": "06/06/2025",
            "comments": "Created by unit test"
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.movement.update_movement_from_form(dbo, "test", post)
        preadoptiondays = (movementdate - entrydate).days + 1
        betweenadoptiondays = (movement2date - returndate).days + 1
        postadoption2days = (currentdate - return2date).days + 1
        predicteddos = preadoptiondays + betweenadoptiondays + postadoption2days
        reporteddos = dbo.query_int(
            "SELECT SUM(DaysOnShelter) FROM animalfiguresonshelter WHERE AnimalID = ?",
            (self.nid,)
        )

        # Animal with two returned adoptions
        self.assertEqual(predicteddos, reporteddos)

        deceaseddate = datetime.datetime(2025, 7, 7)
        dbo.update("animal", self.nid, {"DeceasedDate": deceaseddate})
        asm3.animal.update_animal_figures_onshelter(dbo, self.nid)
        preadoptiondays = (movementdate - entrydate).days + 1
        betweenadoptiondays = (movement2date - returndate).days + 1
        postadoption2days = (deceaseddate - return2date).days + 1
        predicteddos = preadoptiondays + betweenadoptiondays + postadoption2days
        reporteddos = dbo.query_int(
            "SELECT SUM(DaysOnShelter) FROM animalfiguresonshelter WHERE AnimalID = ?",
            (self.nid,)
        )

        # Animal with two returned adoptions followed by death
        self.assertEqual(predicteddos, reporteddos)

        data = {
            "movementid": str(mid2),
            "animal": str(self.nid),
            "adoptionno": "utm2",
            "person": "1",
            "movementdate": "04/04/2025",
            "type": "1",
            "returndate": "",
            "comments": "Created by unit test"
        }
        post = asm3.utils.PostedData(data, "en")
        asm3.movement.update_movement_from_form(dbo, "test", post)
        dbo.update("animal", self.nid, {"DeceasedDate": deceaseddate, "DiedOffShelter": "1"})
        preadoptiondays = (movementdate - entrydate).days + 1
        betweenadoptiondays = (movement2date - returndate).days + 1
        predicteddos = preadoptiondays + betweenadoptiondays
        reporteddos = dbo.query_int(
            "SELECT SUM(DaysOnShelter) FROM animalfiguresonshelter WHERE AnimalID = ?",
            (self.nid,)
        )
    
        # Animal with returned adoptions followed by second non returned adoption with death while off shelter
        self.assertEqual(predicteddos, reporteddos)


    def test_update_foster_variable_animal_data(self):
        asm3.animal.update_foster_variable_animal_data(base.get_dbo())

    def test_update_on_shelter_variable_animal_data(self):
        asm3.animal.update_on_shelter_variable_animal_data(base.get_dbo())

    def test_update_all_animal_statuses(self):
        asm3.animal.update_all_animal_statuses(base.get_dbo())

    def test_update_boarding_animal_statuses(self):
        asm3.animal.update_boarding_animal_statuses(base.get_dbo())

    def test_update_foster_animal_statuses(self):
        asm3.animal.update_foster_animal_statuses(base.get_dbo())

    def test_update_on_shelter_animal_statuses(self):
        asm3.animal.update_on_shelter_animal_statuses(base.get_dbo())

    def test_update_animal_breeds(self):
        asm3.animal.update_animal_breeds(base.get_dbo())

    def test_update_animal_check_bonds(self):
        asm3.animal.update_animal_check_bonds(base.get_dbo(), self.nid)

    def test_location_filter_match(self):
        a = asm3.animal.get_animal(base.get_dbo(), self.nid)
        a.siteid = 2 # site test
        self.assertTrue(asm3.animal.LocationFilter("", 2, "").match(a))
        self.assertFalse(asm3.animal.LocationFilter("", 3, "").match(a))
        a.activemovementtype = None
        a.shelterlocation = 3 # shelter locations
        self.assertTrue(asm3.animal.LocationFilter("3", 0, "").match(a))
        self.assertFalse(asm3.animal.LocationFilter("4", 0, "").match(a))
        a.activemovementtype = 1 # trials
        self.assertTrue(asm3.animal.LocationFilter("-1", 0, "").match(a))
        self.assertFalse(asm3.animal.LocationFilter("-2", 0, "").match(a))
        a.activemovementtype = 2 # fosters
        self.assertTrue(asm3.animal.LocationFilter("-2", 0, "").match(a))
        self.assertFalse(asm3.animal.LocationFilter("-1", 0, "").match(a))
        a.activemovementtype = 8 # retailers
        self.assertTrue(asm3.animal.LocationFilter("-8", 0, "").match(a))
        self.assertFalse(asm3.animal.LocationFilter("-2", 0, "").match(a))
        a.activemovementtype = None
        a.nonshelteranimal = 1 # nonshelters
        self.assertTrue(asm3.animal.LocationFilter("-9", 0, "").match(a))
        self.assertFalse(asm3.animal.LocationFilter("-1", 0, "").match(a))
        # visible animals like "my fosters"
        self.assertTrue(asm3.animal.LocationFilter("-12", 0, str(self.nid)).match(a))
        self.assertFalse(asm3.animal.LocationFilter("-12", 0, "").match(a))

    def test_get_number(self):
        self.assertNotEqual(0, asm3.animal.get_number_animals_on_shelter(base.get_dbo(), base.today(), 1))
        asm3.animal.get_number_litters_on_shelter(base.get_dbo(), base.today())
        asm3.animal.get_number_animals_on_foster(base.get_dbo(), base.today(), 1)

    def test_animal_figures(self):
        asm3.animal.update_animal_figures(base.get_dbo())
        asm3.animal.update_animal_figures_annual(base.get_dbo())

    def test_auto_cancel_holds(self):
        asm3.animal.auto_cancel_holds(base.get_dbo())


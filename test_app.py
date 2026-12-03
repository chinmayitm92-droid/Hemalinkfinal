import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import create_app, can_donate


class FlowTest(unittest.TestCase):
    def test_compatibility(self):
        self.assertTrue(can_donate("O-", "AB+"))
        self.assertFalse(can_donate("A+", "O+"))
        self.assertFalse(can_donate("O+", "O-"))

    def test_full_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(os.path.join(tmp, "t.db"))
            donor, seeker = app.test_client(), app.test_client()
            place = {"city": "Bengaluru", "area": "Whitefield"}
            for c, n in ((donor, "donor"), (seeker, "seeker")):
                r = c.post("/api/auth/signup", json={"name": n, "email": n + "@example.com", "password": "password123"})
                self.assertEqual(r.status_code, 201)
            r = donor.post("/api/donors", json={**place, "blood_group": "O-", "phone": "9000000000", "available": True, "consent": True})
            self.assertEqual(r.status_code, 201)
            found = app.test_client().get("/api/donors/search", query_string={**place, "blood_group": "A+"}).json["data"]
            self.assertEqual(len(found), 1)
            self.assertNotIn("phone", found[0])
            req = {**place, "patient_group": "A+", "hospital": "Test Hospital", "units": 1, "phone": "9000000001"}
            self.assertEqual(app.test_client().post("/api/requests", json=req).status_code, 401)
            r = seeker.post("/api/requests", json=req).json["data"]
            self.assertEqual(r["notified"], 1)
            match = donor.get("/api/dashboard").json["data"]["matches"][0]["id"]
            self.assertEqual(seeker.post(f"/api/matches/{match}/respond", json={"response": "accepted"}).status_code, 404)
            self.assertEqual(donor.post(f"/api/matches/{match}/respond", json={"response": "accepted"}).status_code, 200)
            notes = seeker.get("/api/dashboard").json["data"]["notifications"]
            self.assertIn("9000000000", notes[0]["message"])
            self.assertEqual(seeker.post(f"/api/requests/{r['request_id']}/close", json={"status": "fulfilled"}).status_code, 200)
            stats = seeker.get("/api/stats").json["data"]
            self.assertEqual(stats, {"donors": 1, "active_requests": 0, "connections": 1, "fulfilled": 1})
            self.assertEqual(seeker.post("/api/auth/logout", data="x").status_code, 415)


if __name__ == "__main__":
    unittest.main()

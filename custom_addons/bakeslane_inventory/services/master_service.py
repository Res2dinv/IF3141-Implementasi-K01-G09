from odoo import api, fields, models
from odoo.exceptions import ValidationError
from ..models.guards import authorize_admin


class MasterService(models.AbstractModel):
    _inherit = "bakeslane.service.master"

    @api.model
    def kelola_item(self, data):
        authorize_admin(self.env, action="kelola_item", object_model="bakeslane.item.persediaan")
        if not isinstance(data, dict):
            raise ValidationError("Data item harus berupa objek.")
        payload = dict(data)
        item_id = payload.pop("id", None) or payload.pop("item_id", None)
        Item = self.env["bakeslane.item.persediaan"]
        if item_id:
            item = Item.browse(item_id).exists()
            if not item:
                raise ValidationError("Item persediaan tidak ditemukan.")
            item.write(payload)
            return item
        return Item.create(payload)

    @api.model
    def buat_versi_resep(self, data):
        authorize_admin(self.env, action="buat_versi_resep", object_model="bakeslane.resep")
        if not isinstance(data, dict):
            raise ValidationError("Data resep harus berupa objek.")
        item_val = data.get("item_id")
        item_id = item_val.id if hasattr(item_val, "id") else item_val
        item = self.env["bakeslane.item.persediaan"].browse(item_id).exists()
        if not item or item.jenis != "produk_jadi":
            raise ValidationError("Produk jadi untuk resep tidak valid.")

        komponen_raw = data.get("komponen") or data.get("komponen_ids") or []
        if not komponen_raw:
            raise ValidationError("Resep harus memiliki minimal satu komponen bahan baku.")

        Recipe = self.env["bakeslane.resep"]
        last = Recipe.search([("item_id", "=", item.id)], order="nomor_versi desc", limit=1)
        next_version = data.get("nomor_versi") or ((last.nomor_versi if last else 0) + 1)

        satuan_val = data.get("satuan_id") or item.satuan_id.id
        satuan_id = satuan_val.id if hasattr(satuan_val, "id") else satuan_val
        komponen_cmds = []
        for entry in komponen_raw:
            if isinstance(entry, (list, tuple)):
                komponen_cmds.append(entry)
            elif isinstance(entry, dict):
                c_item = entry.get("item_id")
                c_sat = entry.get("satuan_id")
                komponen_cmds.append((0, 0, {
                    "item_id": c_item.id if hasattr(c_item, "id") else c_item,
                    "jumlah": entry.get("jumlah"),
                    "satuan_id": c_sat.id if hasattr(c_sat, "id") else c_sat,
                }))
            else:
                raise ValidationError("Format komponen resep tidak valid.")

        recipe = Recipe.create({
            "item_id": item.id,
            "nomor_versi": next_version,
            "hasil_acuan": data.get("hasil_acuan", 1.0),
            "satuan_id": satuan_id,
            "berlaku_mulai": data.get("berlaku_mulai") or fields.Date.context_today(self),
            "berlaku_sampai": data.get("berlaku_sampai") or False,
            "status": "draft",
            "komponen_ids": komponen_cmds,
        })
        if data.get("aktifkan", True):
            recipe.action_aktifkan()
        return recipe

    @api.model
    def tetapkan_kelompok(self, item, kelompok):
        authorize_admin(self.env, action="tetapkan_kelompok", object_model="bakeslane.item.persediaan")
        item_rec = (
            self.env["bakeslane.item.persediaan"].browse(item).exists()
            if isinstance(item, int)
            else item.with_env(self.env).exists()
        )
        group_rec = (
            self.env["bakeslane.kelompok.produk"].browse(kelompok).exists()
            if isinstance(kelompok, int)
            else kelompok.with_env(self.env).exists()
        )
        if not item_rec or item_rec.jenis != "produk_jadi":
            raise ValidationError("Hanya produk jadi yang dapat ditetapkan kelompok produknya.")
        if not group_rec or not group_rec.aktif:
            raise ValidationError("Kelompok produk tidak valid atau tidak aktif.")
        item_rec.write({"kelompok_id": group_rec.id})
        return True
